# croc-bleed performance log

Measured 2027-01-01 against official `croc` v11.7.5 (`scripts/bench.py`,
`scripts/e2e_web_cli.py`, 128 MiB hypervm.sh tunnel test). See README "Benchmarks"
for the raw tables.

## v0.0.8 release re-measurement (2027-01-01)

**Method and conditions:** localhost in a shared 4-vCPU container; croc-bleed is the
v0.0.8 release asset `croc-bleed-linux-x64`
(sha256 `cd02da41dc2dffe349b0000e61c6d4a78e94bae6c02473423dea70bbcca0e654`), compared
against official `croc` v11.7.5. The 32 MiB matrix used `scripts/bench.py` local
(3 throughput runs / 5 latency runs per combo) with load contention from other jobs
present during that run; the 128 MiB/VmHWM runs were taken at load ~0 and sha256-verified.
Raw artifacts: `/tmp/opencode/bench-v008.txt` and `/tmp/opencode/measure128-3x.txt`.

### 32 MiB + 4 KiB matrix

| relay | clients (both ends) | 32 MiB throughput avg [runs] | 4 KiB latency avg [runs] |
|-------|---------------------|------------------------------|--------------------------|
| croc-bleed | croc-bleed | 325 MB/s [326 / 315 / 335] | 19 ms [20 / 18 / 17 / 17 / 20] |
| croc-bleed | official croc | 141 MB/s [103 / 106 / 214] | 50 ms [52 / 52 / 53 / 44 / 48] |
| official croc | croc-bleed | 289 MB/s [315 / 331 / 220] | 22 ms [23 / 23 / 21 / 22 / 20] |
| official croc | official croc | 82 MB/s [70 / 60 / 117] | 32 ms [34 / 30 / 31 / 33] |

Values vary on a shared container: official croc's 32 MiB runs swung from 60 to
214 MB/s.

### 128 MiB transfer + VmHWM (3 runs, load ~0, sha256 verified)

| stack (relay / clients) | time | throughput | sender VmHWM | receiver VmHWM | relay VmHWM |
|---|---|---|---|---|---|
| croc-bleed / croc-bleed | 0.30 / 0.32 / 0.40 s | 318 / 425 / 401 MB/s | 15.7 / 17.9 / 15.7 MB | 16.7 / 18.5 / 14.8 MB | 9.3 / 10.1 / 10.1 MB |
| official / official | 0.92 / 0.68 / 0.68 s | 140 / 188 / 188 MB/s | 49.4 / 47.7 / 47.7 MB | 46.9 / 49.1 / 49.1 MB | 47.2 / 47.1 / 48.9 MB |

### Web server (blood-web stack, release binary)

- Idle peak RSS (`VmHWM`): 88.2 MB, 66 threads.
- `GET /app/`: HTTP 200 in ~1.4 ms.

## Issues

### P1 — Relay outbox is unbounded under peer backpressure (FIXED, verified)

**Symptom:** with a 128 MiB transfer through a slow receiver (SSH tunnel to a
hypervm VM, ~3 MB/s), `croc-bleed relay` peaked at **159,152 kB (~155 MB) RSS**
(`VmHWM`), holding the whole file in memory. On a fast local link it was only
~5 MB; the official croc relay stayed 20–47 MB in both cases.

**Cause:** `on_event` (src/relay.blood) reads from a `ST_PIPE` connection and
calls `deliver_to_peer`, which appends to the peer's `outbox`. The source
connection stays watched for `.Readable` regardless of how full the peer's
outbox is, so the outbox grows to match the transfer size.

**Fix:** bounded outbox (`OUTBOX_LIMIT` 2 MiB, `OUTBOX_RESUME` 1 MiB): when the
target outbox reaches the limit, pause readable watching on its source
connection (keeping only an outbox flush watch if needed); when the target
outbox drains below the resume threshold on a writable event, restore the
source's readable watch. TCP flow control then propagates backpressure to the
sender.

**Verified:** same 128 MiB hypervm tunnel transfer with the fix: sha256
matched, sender 49 s, **relay peak 20,004 kB (~19.5 MB)**, down from 159,152 kB.

### P2 — Small-transfer latency ~2.5–3× official croc (FIXED)

**Symptom:** 4 KiB end-to-end transfer: 167–218 ms for croc-bleed clients vs
~68 ms for official croc clients.

**Cause (instrumented milestones, not sampling):** pure-Blood EC scalar
multiplication on P-384/SIEC255, four data-channel PAKE handshakes opened
sequentially, and single-threaded relay PAKE handling.

**Fix:** CIOS Montgomery multiplication (`bigint.Mont`, Jacobian coordinates in
`ec.blood`), parallel data-channel dials (`fork` + PoolTasks), relay handshake
PAKE on the task pool, adaptive channel count (1 channel for small files,
sequential fast path skipping the pool), early/speculative data channel open.
Second pass: 4-bit wNAF scalar multiplication with batch-normalized odd-multiple
tables and a joint double-scalar `Point.scalar_add2` (`wU + xG` / `wV + yG` with
one doubling chain) in `ec.blood`/`spake2.blood`; receiver joins its first data
room before the peer handshake; sender opens its data rooms before the handshake.

**Verified:** 4 KiB transfer 218 ms -> 27-29 ms (official croc 35-45 ms on the
official relay, 68-71 ms on the croc-bleed relay; 32 MiB throughput 224-270 MB/s
vs official 96-156 MB/s). Note: a `subprocess.run(timeout=...)` +
`stdout=DEVNULL` harness added a ~30 ms polling-wait artifact to both binaries
(fixed in scripts/bench.py by using selector-based `communicate`).

### P3 — Whole-file buffering in sender and receiver (FIXED)

**Symptom:** 128 MiB transfer → ~133 MB peak RSS in both sender and receiver;
official croc used 84 MB (sender) / 62 MB (receiver).

**Cause:** `src/client.blood` read each input file whole and buffered received
chunks in memory before writing.

**Fix:** streaming send (64 KiB streaming XXH64 for fileinfo, 32 KiB `pread`
chunks) and streaming receive (chunks written to a temp file via `pwrite`;
contiguous reorder buffer batches ~256 KiB writes; streaming hash re-read
before atomic rename; temp cleaned on error).

**Verified:** 128 MiB transfer sha256 match, 255-331 MB/s, sender RSS 17.8 MB,
receiver RSS 14.6-15.7 MB, relay 9.8 MB (official croc: 50 MB/s, 84/62 MB).

### P4 — Throughput (RESOLVED)

32 MiB localhost: croc-bleed 190-191 MB/s vs official croc 100 MB/s (~1.9x).
128 MiB localhost: 250-327 MB/s vs 50 MB/s (~5x). Over a 3 MB/s SSH tunnel both
pairs are tunnel-bound (~2.7-3 MB/s); the relay stays bounded at 2 MiB outbox.

## Non-issues / external constraints

- Official croc clients over a **tunneled** relay fail with
  `local discovery failed: i/o timeout` (5 s) on their LAN-discovery probe;
  against a directly reachable relay they work fine. Not a croc-bleed bug.
- GO sender `--transport auto` offers a local relay on a dynamic high port that
  the `/ws` bridge's port allowlist cannot reach; use `--transport relay` when
  testing browser interop with official croc as sender.

## Reproduce

```sh
blood build --release croc_bleed.main -o croc-bleed
python3 scripts/bench.py --bleed ./croc-bleed --croc /path/to/croc local
python3 scripts/e2e_web_cli.py --bin ./croc-bleed
```

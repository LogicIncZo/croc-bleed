# croc-bleed performance log

Measured 2027-01-01 against official `croc` v11.7.5 (`scripts/bench.py`,
`scripts/e2e_web_cli.py`, 128 MiB hypervm.sh tunnel test). See README "Benchmarks"
for the raw tables.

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

### P2 — Small-transfer latency ~2.5–3× official croc (OPEN)

**Symptom:** 4 KiB end-to-end transfer: 167–218 ms for croc-bleed clients vs
~68 ms for official croc clients (consistent across runs, localhost).

**Suspected cause:** pure-Blood SPAKE2 P-384 bigint/scalar multiplication
(`src/bigint.blood`, `src/ec.blood`) and extra round trips in
`sender_handshake`/`receiver_handshake`. Not yet profiled.

**Next step:** `blood profile` on a single small transfer once `perf` or
`libprof.so` is available (neither is installed on the test host); compare
handshake milestone timings (croc `--debug` reports `peer-pake-complete`,
`transport-ready`).

### P3 — Whole-file buffering in sender and receiver (OPEN, architectural)

**Symptom:** 128 MiB transfer → ~133 MB peak RSS in both sender and receiver;
official croc used 84 MB (sender) / 62 MB (receiver).

**Cause:** `src/client.blood` reads each input file whole (`Fs.read`) and
buffers received chunks in a `PreparedFile`/sink map before writing.

**Impact:** memory scales linearly with file size; README documents this as a
limitation. Fixing properly needs streaming reads and direct-to-disk chunk
writes (with path traversal checks preserved) — significant work.

### P4 — No transfer throughput advantage on small/medium files (OBSERVED)

32 MiB localhost runs were noisy (~68–147 MB/s for every combo), so no
throughput winner could be established at that size. On 128 MiB localhost,
croc-bleed was 3.2× faster (162 MB/s vs 50 MB/s); over a 3 MB/s SSH tunnel
both were tunnel-bound (~2.7 MB/s).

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

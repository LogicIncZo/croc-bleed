---
title: Faster, leaner transfers: the v0.0.8 performance pass
slug: faster-leaner-transfer-path
date: 2027-01-01
tag: performance
summary: How croc-bleed v0.0.8 closed three measured performance gaps — bounded relay memory under backpressure, a faster small-transfer handshake path, and streaming file I/O — and what the release numbers show.
---

croc-bleed v0.0.8 is out. The release is mostly about one thread of work: making the
transfer path faster and leaner without changing the croc v11.7.5 wire protocol. Three
issues found in the performance log shaped the work — a relay outbox that could grow to
hold an entire file, a small-transfer latency gap against official croc, and whole-file
buffering in the sender and receiver. This post walks through each one and the measurements
taken for v0.0.8. The full log of causes and fixes stays in the repository's
`PERFORMANCE.md`.

## 1. The relay stays small under backpressure

While testing a 128 MiB transfer through a slow receiver over an SSH tunnel (~3 MB/s), the
croc-bleed relay peaked at **~155 MB RSS** (`VmHWM`). On a fast local link it had only been
~5 MB, which hid the problem.

The cause was simple: the relay's event loop kept watching a source connection for
readability even when the peer's outbox was full, so bytes kept accumulating in memory
until they matched the transfer size. The fix bounds the outbox at **2 MiB** with a
**1 MiB** resume threshold: when the target outbox fills, the relay stops watching its
source for readability; once the outbox drains below the resume mark on a writable event,
the readable watch returns. TCP flow control does the rest and pushes backpressure to the
sender.

In the same slow-receiver tunnel test the relay now stayed at **17–20 MB** peak RSS while
the sha256 still matched. On the localhost 128 MiB runs it was only **9.3–10.1 MB**.

## 2. Small transfers: from 218 ms to ~19 ms

A 4 KiB end-to-end transfer used to take 167–218 ms with croc-bleed clients, several times
official croc's ~68 ms in that earlier setup. Instrumented milestones pointed at three
costs: pure-Blood elliptic-curve scalar multiplication for the P-384/SIEC255 handshakes,
opening the data-channel PAKE handshakes sequentially, and single-threaded relay PAKE
handling.

The first pass attacked the arithmetic and the concurrency:

- CIOS Montgomery multiplication with Jacobian coordinates in `bigint` / `ec`.
- Parallel data-channel dials on a task pool, relay handshake PAKE on that pool, and an
  adaptive channel count that uses one channel with a sequential fast path for small
  files.
- Early and speculative data-channel opens.

A second pass cut the curve work further with **4-bit wNAF** scalar multiplication with
batch-normalized odd-multiple tables and a joint double-scalar (`wU + xG`) so a full
SPAKE2 exchange uses one doubling chain instead of two. The receiver now joins its first
data room before the peer handshake, hidden behind the wait, and the sender opens its data
rooms before the handshake begins.

In the v0.0.8 measurement, croc-bleed clients complete the 4 KiB transfer in **19–22 ms**
(19 ms with the croc-bleed relay, 22 ms with the official relay), versus **32–50 ms** for
official croc clients. That brings the path down from the 167–218 ms measured earlier and
closes the latency gap to official croc on the same local setup.

## 3. Streaming I/O: 15–18 MB clients for a 128 MiB file

Sending or receiving a 128 MiB file used to hold the whole file in memory, about **133 MB
peak RSS** in both sender and receiver. The fix keeps I/O streaming: the sender reads 32 KiB
`pread` chunks and computes a streaming XXH64 over the file for `fileinfo`; the receiver
`pwrite`s chunks into a temp file through a contiguous reorder buffer that batches larger
writes, re-reads the file for a streaming hash before the atomic rename, and cleans up the
temp file on error.

With v0.0.8, a 128 MiB localhost transfer (3 runs, sha256 verified, load ~0) measured
**318–425 MB/s** with sender peak RSS **15.7–17.9 MB**, receiver **14.8–18.5 MB**, and
relay **9.3–10.1 MB**. Official croc on the same runs measured **140–188 MB/s** with
sender **47.7–49.4 MB**, receiver **46.9–49.1 MB**, and relay **47.1–48.9 MB**. Client
memory is roughly 8–9× below the earlier whole-file-buffered croc-bleed and about 3× below
official croc here, while throughput is higher.

## What v0.0.8 measures

All numbers below are from the v0.0.8 release asset
`croc-bleed-linux-x64` (sha256 starts `cd02da41`) against official `croc` v11.7.5. The
32 MiB matrix used `scripts/bench.py` local (3 throughput runs / 5 latency runs per combo):

- croc-bleed relay, croc-bleed clients: **325 MB/s** [326 / 315 / 335]; **19 ms** [20 / 18 / 17 / 17 / 20]
- croc-bleed relay, official croc clients: 141 MB/s [103 / 106 / 214]; 50 ms [52 / 52 / 53 / 44 / 48]
- official croc relay, croc-bleed clients: **289 MB/s** [315 / 331 / 220]; **22 ms** [23 / 23 / 21 / 22 / 20]
- official croc relay, official croc clients: 82 MB/s [70 / 60 / 117]; 32 ms [34 / 30 / 31 / 33]

The web server (the new blood-web stack in the release binary) idled at **88.2 MB** peak
RSS (`VmHWM`) across 66 threads and answered `GET /app/` with 200 in **~1.4 ms**.

## Honest measurement notes

These are localhost measurements in a shared 4-vCPU container, not a controlled lab. The
32 MiB runs had load contention from other jobs present during the run; official croc's
32 MiB throughput swung from 60 to 214 MB/s across three runs, which is why the list
above shows both averages and individual runs. The 128 MiB transfers were run at load ~0 and
verified by sha256. Numbers on a quiet machine or a real network will differ; what matters
here is the relative shape and the fixed memory ceilings.

## Reproduce

```sh
blood build --release croc_bleed.main -o croc-bleed
python3 scripts/bench.py --bleed ./croc-bleed --croc /path/to/croc local
python3 scripts/e2e_web_cli.py --bin ./croc-bleed
```

croc-bleed is live at [send.cashlessconsumer.in](https://send.cashlessconsumer.in). The
[docs](https://logicinczo.github.io/croc-bleed/) cover the protocol, CLI, and hosting, and
the [source](https://github.com/LogicIncZo/croc-bleed) is on GitHub, including
`PERFORMANCE.md` with the full issue log.

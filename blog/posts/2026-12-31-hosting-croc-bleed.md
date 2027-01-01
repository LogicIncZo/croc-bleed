---
title: Hosting croc-bleed: a lean stack
slug: hosting-croc-bleed
date: 2026-12-31
tag: hosting
summary: What it actually takes to run croc-bleed — two tiny Blood processes, a minimal TLS edge, and modest hardware requirements. No personal infrastructure details, just the numbers.
---

[croc-bleed](https://send.cashlessconsumer.in) is designed to be cheap to host: two small
Blood processes and a minimal TLS edge. There is no database, no object storage, no build
toolchain at runtime, and no state to back up.

> **Post-quantum key exchange is not supported yet.** The Blood client and relay implement
> classical SPAKE2 v2 only. The official browser client's experimental post-quantum toggle
> works only between two official browser peers; it does not interoperate with the Blood CLI.

## The stack

| Layer | What it is | Footprint |
| --- | --- | --- |
| Relay | `croc-bleed relay`, Blood, bound to `127.0.0.1:9009` + data ports `9010–9013` | ~3 MB RSS |
| Web server | `croc-bleed web`, Blood, bound to `127.0.0.1:9014`; serves `webdist/` + `/ws` bridge | ~90 MB RSS idle (64-worker `/ws` pool; ~171 MB at 64 concurrent bridges) |
| TLS edge | a minimal reverse proxy or platform TLS terminator (HTTPS + WebSocket upgrade) | whatever you already run |
| Disk | one ~1.9 MB binary + ~13 MB web client assets | ~15 MB |

The relay never listens on a public interface in this layout: browsers connect to the web
server's `/ws` endpoint, which copies encrypted frames to the local relay. Only 80/443 need
to be reachable from the internet. If you only need CLI transfers, skip the web server and
expose the relay's TCP ports directly (control port plus data ports; five TCP ports by
default).

## Hardware constraints

- **Memory:** ~90 MB of RSS idle for the web server (64-worker `/ws` pool, ~171 MB at 64
  concurrent bridges) plus ~3 MB for the relay. A 1 vCPU / 512 MB host is comfortable; 256 MB
  is tight under concurrent browser transfers.
- **CPU:** effectively idle when no transfer is running; the loops sleep until a socket is
  ready. During transfers, CPU scales with throughput because the relay copies bytes.
- **Network:** bandwidth is the real limit. Every byte of a transfer crosses the host twice
  (sender → relay → receiver), all of it end-to-end encrypted. Nothing is decrypted, hashed,
  or written to disk by the relay.
- **Disk:** ~15 MB; no storage volume or database required. Files are never persisted.
- **TLS edge:** allow WebSocket upgrades, disable proxy buffering for `/ws`, and keep read
  timeouts long (large transfers can keep one connection open for a while). Certificate
  renewal needs an ACME client (HTTP-01 on port 80, or DNS-01).
- **Addressing:** if the host's public IP can change, point a DNS `A` record at it and update
  it when the address changes.

## Keeping it leaner

- Run the relay on loopback and bridge browsers through the web server — one public port.
- Skip the TLS edge entirely if your hosting platform terminates HTTPS for you.
- Skip the web server if you only need CLI transfers.
- Everything that handles transfer bytes (relay and web server) is Blood; only the TLS
  terminator is outside the Blood implementation today. Eliminating that last piece would
  mean TLS and certificate management in Blood — a possible future step, not done yet.

## Try it

Open [send.cashlessconsumer.in](https://send.cashlessconsumer.in), drop files in Send, share
the three-word code, and receive them in another browser tab. For a CLI sender that can reach
the local relay, run:

```sh
croc-bleed send --relay 127.0.0.1:9009 --pass <relay-password> file.bin
```

and open `https://send.cashlessconsumer.in/?code=<code>` in a browser.

The original croc — and its docs — live at [getcroc.com](https://getcroc.com/) and
[github.com/schollz/croc](https://github.com/schollz/croc).

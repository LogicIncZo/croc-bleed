---
title: Introducing croc-bleed: the croc protocol in Blood
slug: hello-croc-bleed
date: 2026-12-31
tag: announcement
summary: A clean-room implementation of the croc v11 file-transfer protocol, written end to end in Blood — relay, CLI, and web client server, verified byte-for-byte against the official binary.
---

There is a new way to run croc-compatible transfers on the open web: **croc-bleed** is a clean-room implementation of
the croc v11.7.5 wire protocol, written entirely in [Blood](https://github.com/anomalyco/blood) — the
new native-compiling systems language from Anomaly. No Go, no WebAssembly engine, no C crypto
bindings: one small native binary for the relay, the CLI, and the web server.

## Why rebuild croc?

The original [croc](https://getcroc.com/) by Zack Scholl is excellent software, and it already
does the hard part: an end-to-end encrypted file transfer that works between any two machines
with a three-word code. Its [protocol](https://github.com/schollz/croc) is documented, pragmatic,
and small enough to study. croc-bleed exists to answer a narrower question: **what does a
clean-room croc-compatible implementation look like rebuilt from scratch in Blood?**

That means implementing the cryptography and networking in a language whose standard library
already provides X25519, SHA-2, AES-GCM, ChaCha20-Poly1305, HKDF, PBKDF2, scrypt, XXH64, raw
DEFLATE and cooperative polling sockets — and writing the elliptic-curve pieces Blood doesn't
ship yet (SIEC255 and P-384 SPAKE2) by hand.

## What works today

- **Relay** — `croc-bleed relay` speaks the same TCP framing, SIEC255 SPAKE2 handshake,
  PBKDF2/AES-GCM room authentication, room pairing, keepalives and raw pipe as the official relay.
- **CLI** — `send` / `receive` with code-phrase parsing, P-384 identity-bound SPAKE2 v2, HKDF key
  schedule, confirm tags, `externalip`, `fileinfo`, `recipientready`, position-tagged chunks,
  XXH64 verification and clean shutdown.
- **Web server** — `croc-bleed web` serves the official v11.7.5 React/Vite client, `/config.js`,
  `/healthz`, and the opaque `/ws` WebSocket-to-relay TCP bridge that lets browsers transfer files.
- **Code phrases** — the 7,223-word v11.7.5 wordlist and room derivation.

It is live at [send.cashlessconsumer.in](https://send.cashlessconsumer.in). You can send files
between two browser tabs there, or send from a local CLI into a browser on the same relay.
Post-quantum key exchange is **not supported yet**.

## How it was checked

- `blood check`, `blood test` (46 tests), `blood lint`, `blood build`.
- Exact match against Go `pake/v3.2.2` deterministic SPAKE2 vectors for both SIEC255 and P-384.
- Byte-for-byte transfers with the official croc v11.7.5 binary in all three directions:
  official → Blood, Blood → official, and Blood → Blood, using a Blood-hosted relay.
- The official v11.7.5 web client, served by the Blood web server, received a random binary file
  from a Blood CLI sender through the `/ws` bridge in headless Chromium.

## What it is not

croc-bleed implements the **legacy SPAKE2 v2, non-bundle subset** of croc. That is the part
official peers fall back to when a client advertises no extra features, so it interops cleanly
with default official v11.7.5 clients. It does **not** implement post-quantum (`pqpake`), SAS
confirmation, stored transfers, bundles, resume ranges, or folders/symlinks. Official peers
forced to `--pake pq` or `--confirm` cannot interoperate.

> croc-bleed stands on croc's design. The original croc — the software that runs
> [getcroc.com](https://getcroc.com/) — is by Zack Scholl. Read its
> [docs and blog](https://getcroc.com/blog/) and [source](https://github.com/schollz/croc).

**Post-quantum note:** croc-bleed does **not support post-quantum key exchange yet**. It uses
classical SPAKE2 v2 only (no `pqpake` / ML-KEM). Post-quantum support is on the roadmap.

Next up: protocol internals in [How croc-bleed speaks croc](/blog/how-croc-bleed-speaks-croc/)
and hosting in [Hosting croc-bleed: a lean stack](/blog/hosting-croc-bleed/).

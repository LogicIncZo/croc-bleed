---
title: How croc-bleed speaks croc
slug: how-croc-bleed-speaks-croc
date: 2026-12-31
tag: protocol
summary: The wire format, the two SPAKE2 layers, the chunk flow, and the web bridge — a tour of what it takes to be a croc peer.
---

croc's protocol is a small stack that does a lot with a little. croc-bleed implements the v11.7.5
subset where both peers advertise no optional features. Here is what that entails.

## Frames and messages

Every TCP payload — relay control, relay data, or peer control — is framed the same way:

```
"croc" (4 bytes) + uint32 little-endian length + payload
```

The payload cap is 64 MiB. Keepalives are framed payloads containing a single `0x01` byte, which
every connection silently skips. After a relay pairs two peers, it stops parsing and pipes bytes
verbatim.

Control messages are JSON with `t`, `v`, `m`, `b`, `b2`, `n`, `f` fields (`b`/`b2` base64). Every
control message is raw-DEFLATE compressed — even unencrypted ones — and, once the peer traffic key
exists, encrypted with AES-256-GCM as `nonce(12) || ciphertext || tag(16)` with no AAD.

## Two SPAKE2 layers

1. **Relay handshake — SIEC255 SPAKE2.** Client and relay run SPAKE2 over the SIEC255 curve with the
   fixed weak password `[1,2,3]`. The client generates an 8-byte salt; both derive
   `strongKey = SHA256(pw ‖ Xu‖Xv‖Yu‖Yv‖Zu‖Zv)`, then `PBKDF2-HMAC-SHA256(strongKey, salt, 100, 32)`.
   Password, room, banner and status are AES-GCM frames. The relay's banner is the comma-joined list
   of data ports; the relay also reports the peer address it saw.
2. **Peer handshake — P-384 SPAKE2 v2.** The receiver initiates. Both sides build identity-bound
   transcripts (purpose `peer-transfer`, the room, and ordered role labels `receiver`/`sender`).
   The sender picks a 32-byte salt. From the SPAKE2 session key and a framed transcript, HKDF-SHA256
   derives a 96-byte block: traffic key, confirm-A key, confirm-B key. HMAC-SHA256 over the
   transcript confirms each side before any file metadata moves.

Blood's standard library has X25519, hashes, AEADs and KDFs, but not the curve arithmetic these
two curves need. croc-bleed therefore ships a compact big-integer implementation (`bigint.blood`),
short-Weierstrass point arithmetic for P-384 and SIEC255 (`ec.blood`), and the SPAKE2 state machine
with the exact fixed points and JSON field names (`spake2.blood`). They are tested against
deterministic vectors generated from the Go `pake/v3.2.2` package.

## Moving the file

After the handshake the receiver opens the data rooms `<room>-0`, `<room>-1`, … one per port in the
relay banner, then the peers confirm the channel with `externalip`. The sender offers a `fileinfo`
message containing `SenderInfo`: a list of `FileInfo` entries with name, size, and an XXH64 of the
file, base64-encoded. For each file the receiver replies `recipientready`, then the sender streams
chunks:

```
uint64 LE absolute offset || up to 32768 bytes of file data
```

Each chunk is optionally raw-DEFLATEd, sealed with AES-256-GCM under the peer traffic key (fresh
12-byte nonce), and written as a croc frame on any data connection. Chunks are position-tagged, so
they may arrive out of order or on different sockets. croc-bleed sends uncompressed chunks
(`NoCompress: true`) for simplicity and accepts compressed ones from official peers. When all
bytes land, the receiver checks the XXH64 hash, sends `close-sender`, and the sender answers
`close-recipient`. After the last file both sides exchange `finished`.

## The web bridge

Browsers cannot open raw TCP sockets, so the official web client talks to a `/ws` WebSocket on the
same origin as the page. That endpoint is deliberately dumb: it dials the relay's control or data
port and copies bytes in both directions. Client-to-server WebSocket binary messages carry croc
frames; server-to-client, each TCP read of up to 64 KiB becomes one binary message. The browser
reassembles frames from the byte stream.

croc-bleed's `web.blood` implements this bridge with a single Poll loop: HTTP/1.1 parsing, static
files with SPA fallback, `/config.js`, `/healthz`, the RFC6455 handshake and framing, ping/pong,
fragmentation, port and address allowlists, and Origin checks.

## Post-quantum: not yet

croc-bleed does **not support post-quantum key exchange yet**. Its peer handshake is classical
SPAKE2 v2 over P-384; it does not advertise `pake-pq-v3` and cannot speak `pqpake`. Official
peers with `--pake auto` downgrade safely to SPAKE2 when talking to croc-bleed, but a peer
forced to `--pake pq` will not interoperate. The official browser client's experimental PQ
toggle only works between two browser peers running the official client — the Blood CLI is
classical-only for now.

## Compatibility traps worth knowing

- The relay handshake has the **client** generate the salt.
- `pake-confirm` is sent **unencrypted** (still raw-DEFLATE framed) by official v11.7.5 peers.
- Keepalives are framed `0x01` payloads, not raw bytes.
- Official receivers run a local-IP probe (`pake1`/`pake2`, then encrypted `ips?`) before the normal
  handshake; a sender must answer it or the receiver stalls.
- A relay must drain readable data on hangup before closing, or a peer's final frame can be lost.

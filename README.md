# croc-bleed

A clean-room Blood implementation of the `croc` v11.7.5 wire protocol — the end-to-end
encrypted file transfer tool behind [getcroc.com](https://getcroc.com/).

Written entirely in [Blood](https://github.com/anomalyco/blood) (0.0.28): no Go, WASM,
or C crypto dependency. All crypto is from `std.crypto` / `std.hash`, except SPAKE2
elliptic-curve arithmetic implemented in `bigint.blood` + `ec.blood` + `spake2.blood`.

> Blood's crypto is early pre-alpha and unaudited; do not use this for production transfers.

## What works

- `croc` TCP framing (`"croc"` + u32 LE length + payload), 64 MiB cap, `0x01` keepalive skipping.
- Relay handshake: SPAKE2 over SIEC255 with `[1,2,3]`, PBKDF2-HMAC-SHA256(100), AES-256-GCM.
- Relay server: multiple ports, room pairing, ping/pong, keepalives, opaque bidirectional pipe
  (single-threaded cooperative `std.sys.Poll` event loop).
- Peer handshake: identity-bound SPAKE2 v2 over P-384, HKDF-SHA256 key schedule, HMAC confirm tags,
  local-IP probe (`pake1`/`pake2`/`ips?`), `externalip` channel confirmation.
- Transfer: `fileinfo` / `recipientready` / position-tagged AES-256-GCM chunks over data rooms,
  XXH64 verification, `close-sender` / `close-recipient` / `finished`, zero-length files.
- Code phrases: 7223-word v11.7.5 wordlist, 3-word / 4-word / legacy parsing, room SHA-256,
  relay selection index.
- CLI: `relay`, `send`, `receive` with `--relay`, `--pass`, `--code`, `--bind`, `--port`, `--data-ports`.

## Build and use

```sh
blood check && blood test && blood lint
blood build croc_bleed.main -o croc-bleed

# Terminal 1 — run the relay (defaults 127.0.0.1:9009, data 9010..9013, pass pass123)
./croc-bleed relay

# Terminal 2 — send (prints a generated 3-word code if --code is omitted)
./croc-bleed send --code word-one-two file.bin

# Terminal 3 — receive into the current directory
./croc-bleed receive word-one-two
```

Interoperates with the official CLI, e.g.:

```sh
croc --relay 127.0.0.1:9009 --pass pass123 --yes send --code word-one-two file.bin
./croc-bleed receive word-one-two
```

(Official croc receive uses `croc [flags] <code>`, not `croc receive <code>`.)

## Verified

- `blood check`, `blood test` (25 tests, including exact Go `pake/v3.2.2` SPAKE2 vectors for
  SIEC255 and P-384), `blood lint` (0 findings), `blood build`.
- Bidirectional byte-for-byte interop with official `croc` v11.7.5 (250 KB random binary,
  small text, and empty file) in all three directions: official → Blood, Blood → official,
  Blood → Blood, using a Blood-hosted relay.

## Limitations

- Implements the legacy SPAKE2 v2 / non-bundle subset. No post-quantum (`pqpake`), SAS
  confirmation, stored transfers, bundles, resume ranges, folders/symlinks, or web UI.
- Advertises no extra `pake.Features`, so official v11.7.5 peers downgrade to this subset.
  Official peers forced to `--pake pq` or `--confirm` cannot interoperate.
- Relay peer address is reported as `127.0.0.1:0` (Blood's `std.sys.Net` has no remote-peer API).
- Files are buffered in memory during send/receive; `--relay` parses `host:port`, not bracketed IPv6.

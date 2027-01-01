# croc-bleed

A clean-room Blood implementation of the `croc` v11.7.5 wire protocol — the end-to-end
encrypted file transfer tool behind [getcroc.com](https://getcroc.com/).

Docs: **https://logicinczo.github.io/croc-bleed/** · Site: https://send.cashlessconsumer.in · Blog: https://send.cashlessconsumer.in/blog/
Prebuilt binaries: **https://github.com/LogicIncZo/croc-bleed/releases** (Linux x64 / arm64, macOS arm64, Windows x64).

CI/CD: `.github/workflows/ci.yml` runs `blood check`, `blood test`, `blood lint` and a Linux x64 build on every push/PR; `.github/workflows/release.yml` builds all four targets on `v*` tags and publishes a GitHub Release with `SHA256SUMS.txt`.

Written entirely in [Blood](https://github.com/anomalyco/blood) (0.0.30): no Go, WASM,
or C crypto dependency. All crypto is from `std.crypto` / `std.hash`, except SPAKE2
elliptic-curve arithmetic implemented in `src/bigint.blood` + `src/ec.blood` + `src/spake2.blood`.
It is no longer dependency-free: `package.blood` pins `web.build` and `web.http`
from [`anomalyco/blood-web`](https://github.com/anomalyco/blood-web) at rev
`85682a589838882ca34cfdb18b54f6b32c8870de` (no tags; experimental, Blood 0.0.30) plus Blood's
`http` and `tls` packages, and `package.lock` pins all 15 transitive deps. Builds need network
access (or a warmed package cache) to fetch the pinned git dep + Blood packages.

> Blood's crypto is early pre-alpha and unaudited; do not use this for production transfers.
>
> **Post-quantum key exchange (PQC) is not supported yet.** croc-bleed implements classical
> SPAKE2 v2 only — no `pqpake` / ML-KEM, no `pake-pq-v3`. Official peers using `--pake auto`
> downgrade to SPAKE2; peers forced to `--pake pq` cannot interoperate.
>
> croc-bleed follows the [OpenFlaw manifesto](https://logicinczo.github.io/OpenFlaw/):
> don't hide your flaws — ship anyway. The full list lives in [Limitations](#limitations).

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
- Web server (`croc-bleed web`): serves the official v11.7.5 React/Vite web client from `webdist/`,
  `/config.js`, `/healthz`, curl/wget installer negotiation (`default.txt`), SPA fallback, cache headers,
  and the `/ws` RFC6455 WebSocket-to-relay TCP bridge (port/address allowlist, Origin check, 64 KiB
  server→browser messages, ping/pong, fragmentation, multiple concurrent sessions). HTTP/static/
  `/config.js`/`/healthz` now run over blood-web `web.http` + `pkg/http` (`http.StreamApp` layer,
  `Reactor`/`SocketTransport` event loop, exact response serializer); `/ws` keeps the same
  semantics on a 16-worker raw-fd bridge queue.
- Site shell build (`scripts/build_site.py`): thin wrapper over `blood run
  croc_bleed.sitebuild.main`, which uses blood-web `web.build.Site` to write the branded landing
  (`/`), the rebranded `/app/` shell and `default.txt`; the official React/Vite SPA, engine
  worker, Go SSH WASM/xterm, blog and brand assets stay static files (hybrid build).
- CLI: `relay`, `send`, `receive`, `web`, `config`, `setup` with `--relay`, `--pass`, `--code`,
  `--bind`, `--port`, `--data-ports`, `--public`, `--relays`, `--ports`, `--dist`, `--relay-host`,
  `--relay-port`, `--config`, and JSON config file / env precedence.
- Config/setup workflow: `croc-bleed setup --relay public|own ... --tunnel none|opentunnel`
  and `croc-bleed config path|show|get|set|unset|reset`, documented below and in the tracked
  agent skill `skills/croc-bleed/SKILL.md`.

## Brand

Assets in `brand/` (also served at `/brand/`): badge mark with the croc-and-blood-drop,
dark/light lockups, wordmark, favicon, 1200×630 social card pointing at `send.cashlessconsumer.in`,
and palette/typography rules — see `brand/README.md`.
Palette: Ink `#0B0E11`, Bone `#F5F0E6`, Crimson `#D7263D`, Croc Green `#1F9E8E`, Slate `#8A94A6`.
Regenerate PNGs with `bash brand/render.sh`.

## Live

- **`https://send.cashlessconsumer.in`** — Blood web server (`127.0.0.1:9014`) + relay
  (`127.0.0.1:9009–9013`) behind a minimal TLS edge; official v11.7.5 SPA in `webdist/`,
  branded landing at `/`, app at `/app/`.
- **Blog:** `https://send.cashlessconsumer.in/blog/` — authored in `blog/posts/*.md`, built by
  `python3 scripts/build_blog.py` into `webdist/blog/` (replaces upstream croc blog pages there;
  includes clearly labelled upstream-credit links to the original croc project and blog). Landing/`/app/` branding comes from
  `site/index.html` + `python3 scripts/build_site.py` (a thin wrapper over the Blood
  `croc_bleed.sitebuild.main` program, using blood-web `web.build.Site`; the official
  React/Vite SPA, engine worker, SSH WASM and blog remain static assets).
- **Hosting footprint:** `croc-bleed relay` ~3 MB RSS, `croc-bleed web` ~90 MB RSS idle
  (64-worker `/ws` pool; ~171 MB with 64 concurrent bridges), ~15 MB disk total; idle CPU
  negligible (workers block on a semaphore, reactor polls); bandwidth-bound; no database or
  object storage; files never stored. Any 1 vCPU / 512 MB host with a TLS edge and a DNS A
  record is enough. See `blog/posts/2026-12-31-hosting-croc-bleed.md` for requirements.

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

# Optional: web client (official v11.7.5 dist is in webdist/)
./croc-bleed web --bind 127.0.0.1:9014 --public localhost:9014 \
  --relay-host 127.0.0.1 --relay-port 9009 --ports 9009,9010,9011,9012,9013 \
  --pass pass123 --dist webdist
# open http://localhost:9014/?code=word-one-two to receive in a browser
```

`webdist/` is mirrored from the official `croc-web` v11.7.5 release by
`python3 scripts/mirror_webdist.py` (113 files, ~12.2 MiB). `config.js` is dynamic and excluded.
Regeneration order is `scripts/mirror_webdist.py` → `scripts/build_blog.py` →
`scripts/build_site.py`; the last is a wrapper running `blood run croc_bleed.sitebuild.main`
so the site shell needs the pinned blood-web dependency (already fetched by any normal build).

First builds fetch the pinned `blood-web` git rev and Blood packages from `package.lock`; after
that they work from the local package cache.

Interoperates with the official CLI, e.g.:

```sh
croc --relay 127.0.0.1:9009 --pass pass123 --yes send --code word-one-two file.bin
./croc-bleed receive word-one-two
```

(Official croc receive uses `croc [flags] <code>`, not `croc receive <code>`.)

## Configuration and agent setup

All subcommands read a JSON config file. Precedence: **CLI flag > env (`CROC_BLEED_RELAY`,
`CROC_BLEED_PASS` for those two keys only) > config file > built-in defaults**. Config path
resolution: `--config PATH` > `CROC_BLEED_CONFIG` > `$XDG_CONFIG_HOME/croc-bleed/config.json` >
`$HOME/.config/croc-bleed/config.json`; a missing file means default settings. If the implicit
default config path cannot be read (e.g. an inaccessible HOME under a hardened systemd unit),
croc-bleed falls back to defaults; an explicit `--config`/`CROC_BLEED_CONFIG` that is unreadable
is an error.

| key | default | notes |
|---|---|---|
| `relay` | `1.getcroc.com:9009` | `HOST:PORT`, non-zero port |
| `pass` | `pass123` | shared relay password |
| `bind` | `127.0.0.1` | relay bind host |
| `port` | `9009` | relay control port (`1..65535`) |
| `data_ports` | `[9010,9011,9012,9013]` | non-empty array of ports |
| `web_bind` | `127.0.0.1:9014` | web listen `HOST:PORT` |
| `web_public` | `localhost:5173` | public `HOST[:PORT]` shown to the web client |
| `web_dist` | `webdist` | static web assets directory |
| `web_relays` | unset (derived from `relay`) | optional list of relay `HOST:PORT` |
| `relay_mode` | `public` | informational: `public` or `own` |

The file stores only keys explicitly set; `--config PATH` is accepted by `relay`, `web`, `send`,
`receive`, `config`, and `setup`.

```sh
# Inspect / edit the config
croc-bleed config path
croc-bleed config show
croc-bleed config get relay
croc-bleed config set pass s3cret
croc-bleed config unset web_relays
croc-bleed config reset

# Setup: default public getcroc.com relay (zero infrastructure)
croc-bleed setup --relay public --json
# -> writes relay=1.getcroc.com:9009, pass=pass123 (unless --pass/existing)

# Setup: self-hosted relay + public web UI through opentunnel
croc-bleed setup --relay own --pass "$(openssl rand -hex 16)" \
  --web-dist "$PWD/webdist" --tunnel opentunnel --profile my-croc-profile --json
```

`setup` writes config only — it does not start servers. `--relay own` writes
`relay=127.0.0.1:<port>` (default `127.0.0.1:9009`), `relay_mode=own`, and `bind`/`port`/
`data_ports`; `--bind`, `--port`, and `--data-ports` are rejected with `--relay public`.
`--tunnel opentunnel` runs `opentunnel --profile NAME route add @ <web-bind>` and `opentunnel
--profile NAME status`, reads the `Hostname:` line, and stores `web_public` as that
`<host>.opentunnel.xyz` name; if `opentunnel` is missing or fails, setup exits 1 without writing
config. `--json` prints the resulting fields (`config_path`, `relay`, `pass`, `bind`, `port`,
`data_ports`, `web_bind`, `web_public`, `web_dist`, `web_relays`, `relay_mode`, and
`tunnel_host` when a tunnel was created).

**Tunnel limitation:** opentunnel is a blind TLS tunnel exposing one TCP port per route (the
web server on 9014). The web UI's `/ws` bridge makes browser ↔ CLI transfers work through it,
but the croc relay protocol itself uses five plain TCP ports (control 9009 + data 9010–9013),
which one single-port TLS tunnel cannot carry. Remote CLI peers must use the default public
relay `1.getcroc.com:9009` (or a relay whose ports are directly reachable); own-relay +
opentunnel serves browser transfers publicly and local CLI transfers over `127.0.0.1:9009`.

Start servers after setup (ports 9009–9013 TCP + web 9014 unless bound elsewhere):

```sh
./croc-bleed relay &
./croc-bleed web --dist "$PWD/webdist" &
```

Agent-facing instructions live in the tracked skill `skills/croc-bleed/SKILL.md` (also
symlinked into the local OpenCode skills directory on machines where it is installed at
`/root/.config/opencode/skills/croc-bleed`).

## Verified

- `blood check`, `blood test` (74 tests, including exact Go `pake/v3.2.2` SPAKE2 vectors for
  SIEC255 and P-384), `blood lint` (0 findings), `blood build`.
- Bidirectional byte-for-byte interop with official `croc` v11.7.5 (250 KB random binary,
  small text, and empty file) in all three directions: official → Blood, Blood → official,
  Blood → Blood, using a Blood-hosted relay.
- Full end-to-end matrix passes (`scripts/e2e_web_cli.py`, headless Chromium via Playwright,
  SHA-256 verified): CLI → browser 200 KiB (multi-channel) and 4 KiB (single channel),
  browser → CLI 200 KiB, official `croc` (`--transport relay`) → browser, CLI ↔ CLI
  croc-bleed, CLI bleed → official croc and official croc → bleed. The SPA's accept step is
  a real user action; for headless runs the script stubs `showDirectoryPicker` so the SPA
  uses its automatic-download fallback instead of the native folder picker.
  CI installs Playwright + Chromium and runs this E2E after the build.

## Benchmarks

`python3 scripts/bench.py --bleed ./croc-bleed --croc /path/to/croc local` (32 MiB random
file, 3 runs per combo). Localhost, 2027-01-01, shared container (optimized build: Montgomery
EC arithmetic, parallel/adaptive data channels, streaming I/O):

| relay | clients (both ends) | 32 MiB throughput (avg) | 4 KiB transfer |
|-------|---------------------|-------------------------|----------------|
| croc-bleed | croc-bleed | **224–242 MB/s** | **27–28 ms** |
| croc-bleed | official croc | 116–216 MB/s | 68–71 ms |
| official croc | croc-bleed | **182–270 MB/s** | **29 ms** |
| official croc | official croc | 96–156 MB/s | 35–45 ms |

The 4 KiB path was made faster by 4-bit wNAF scalar multiplication with a joint
double-scalar (`wU + xG`) in `src/ec.blood`, by joining the receiver's first data room
before the peer handshake (hidden behind the wait), and by opening the sender's data rooms
before the handshake. On the same relay croc-bleed is ~25–35 % faster than official croc
(27–29 ms vs 35–45 ms); through the croc-bleed relay official croc measures 68–71 ms.

Timing note: subprocess timers using `subprocess.run(timeout=...)` or `Popen.wait(timeout=)`
with `stdout=DEVNULL` wait via CPython's polled-wait backoff (up to 50 ms sleep) and inflate
small-transfer times by ~30 ms for both binaries; `scripts/bench.py` uses selector-based
`communicate` and reports the real times above.

### 128 MiB transfer & peak RSS (`VmHWM`)

Localhost 128 MiB random file, both directions byte-exact:

| stack (relay / clients) | time | throughput | sender RSS | receiver RSS | relay RSS |
|---|---|---|---|---|---|
| croc-bleed / croc-bleed (streaming) | 0.39–0.50 s | **255–331 MB/s** | **17.8 MB** | **14.6–15.7 MB** | **9.8 MB** |
| official / official | 2.5 s | 50 MB/s | 84 MB | 62 MB | 47 MB |

Remote hypervm.sh VM relay through an SSH tunnel (~3 MB/s tunnel ceiling), 128 MiB
byte-exact (sha256 verified): with the bounded relay outbox (2 MiB) the relay stayed
17–20 MB even when the receiver was slower than the sender (was 155 MB before the fix).
Full browser ↔ CLI E2E also passes with the relay on the remote VM through the tunnel
(`scripts/e2e_web_cli.py --external-relay 127.0.0.2:9009`). Official croc clients over
the tunneled relay hit a 5 s `local discovery failed: i/o timeout` on their LAN-discovery
probe; they work fine against a directly reachable relay.

## Limitations

- Implements the legacy SPAKE2 v2 / non-bundle subset. **No post-quantum (`pqpake` / ML-KEM)
  yet**, no SAS confirmation, bundles, resume ranges, folders/symlinks.
- Web server has no stored-transfer (`--store-dir`) backend: `/config.js` reports `store.enabled=false`.
  Direct browser↔CLI and browser↔browser transfers work against the official dist.
- Web HTTP parser is blood-web `pkg/http`: parser limits are its defaults (8 KiB head, 32
  headers, 1 MiB body; the old server allowed 64 KiB) and encoded-slash traversal targets
  (`%2f`) get a 400 before routing (still rejected; old server returned 404). Malformed
  request heads, `OPTIONS *` and HTTP/1.0 upgrade attempts receive `pkg/http` 426 responses;
  unknown methods get the parser's 501 instead of the old 405, and `Expect: 100-continue` is
  not answered. `/ws` admits at most 64 concurrent sessions (overflow returns `503` with
  `websocket capacity exhausted` before dialing), resolves relay hosts at startup with a 2 s
  bounded non-blocking upstream dial, and sweeps stale pending upstreams after 5 s.
- The web client assets are read from `webdist/` at runtime, not embedded in the binary.
- Advertises no extra `pake.Features`, so official v11.7.5 peers downgrade to this subset.
  Official peers forced to `--pake pq` or `--confirm` cannot interoperate.
- Relay peer address is reported as `127.0.0.1:0` (Blood's `std.sys.Net` has no remote-peer API).
- Files are streamed from/to disk in 32 KiB chunks (sender/receiver peak RSS ~15–18 MB for a 128 MiB transfer); `--relay` parses `host:port`, not bracketed IPv6.

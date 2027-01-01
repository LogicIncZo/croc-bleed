# croc-bleed

Clean-room Blood implementation of the `croc` v11.7.5 wire protocol. Root Blood package
(`package.blood` at the root, namespace `croc_bleed`, `src: "src"`), entry
`croc_bleed.main` → CLI subcommands `relay` / `send` / `receive` (alias `recv`) / `web` /
`config` / `setup`. Not dependency-free: `package.blood` pins `web.build` and `web.http`
from `anomalyco/blood-web` at rev `85682a589838882ca34cfdb18b54f6b32c8870de` (no tags;
experimental, Blood 0.0.30) plus `std` packages `http` and `tls`, and `package.lock`
pins all 15 transitive deps. Builds/CI need network or a warmed package cache to fetch
the pinned git dep + Blood packages.

## Read first
- `CONTRACT.md` — the protocol contract: constants, exact JSON key names/order, per-module
  specs. Its "File ownership (lane A/B/C)" headings are historical, not current structure.
- `README.md` — feature status, verified interop, benchmarks, limitations (no PQC/pqpake,
  no bundles/resume/folders, no `--store-dir`).
- `PERFORMANCE.md` — perf issue log with measured causes/fixes; read before perf work.
- Blood skill `/home/workspace/Skills/blood/SKILL.md`; `blood guide <topic>` (`blood guide list`;
  useful ones here: `language`, `std`, `effects`, `traps`, `testing`, `concurrency`, `perf`).

## Commands
- Inner loop `blood test`; finish gate `blood check && blood lint` (verified green on
  2027-01-01: check ok, 0 lint findings, 74/74 tests). CI runs all three plus a `--release`
  build and the browser E2E.
- Dependencies and caps: `package.blood` declares `.Blood` deps `http` and `tls`, direct
  `web.build` (caps Fs+Stdio) and `web.http` (caps Clock/Fs/Net/Process/Random/Scheduler),
  and grants `web.http -> http -> schedule` and `web.http -> http -> tls.io`. `package.lock`
  pins the whole graph; keep it in sync when touching `package.blood`. First build needs
  network access (or a warmed cache) for the blood-web git rev and the Blood packages.
- Config and setup: `src/config.blood` holds the JSON config schema/defaults/validation and
  `src/main.blood` implements `config path|show|get|set|unset|reset` and `setup --relay
  public|own ... --tunnel none|opentunnel`. Config file path: `--config PATH` >
  `CROC_BLEED_CONFIG` > `$XDG_CONFIG_HOME/croc-bleed/config.json` >
  `$HOME/.config/croc-bleed/config.json`. Effective values: CLI flag > env
  (`CROC_BLEED_RELAY`, `CROC_BLEED_PASS`) > config file > defaults (`relay
  1.getcroc.com:9009`, `pass pass123`, `bind 127.0.0.1`, `port 9009`, data ports
  9010–9013, `web_bind 127.0.0.1:9014`, `web_public localhost:5173`, `web_dist webdist`,
  `relay_mode public`). `setup` writes config only and never starts servers.
- Single test: `blood test -k <substring>` (`--exact` for the full name); `blood test --list`
  to enumerate. `blood lint --fix [--dry-run]` exists; lint exits 1 on warnings.
- Parallel agents/lanes must each use their own store:
  `blood --db /tmp/opencode/blood-db-<lane> check|test|lint` — otherwise they contend on
  `.blood/store`.
- Build: `blood build croc_bleed.main -o croc-bleed` (`--release` for optimized; needs
  clang/lld). **`croc-bleed` is a tracked binary** — building to that name dirties the tree;
  use another `-o` for scratch builds unless you mean to update it.
- Toolchain: local `blood`, CI, `README.md` and `CONTRACT.md` are aligned on **0.0.30**.
  Keep them in sync on toolchain bumps.
- E2E (headless Chromium via Playwright, needs `pip install playwright` +
  `playwright install chromium`):
  `python3 scripts/e2e_web_cli.py --bin <binary> [--base-port 19509] [--croc-bin /path/to/croc]`
  Uses ports base..base+5 and fails early if they are busy. `--external-relay HOST:PORT`
  reuses a running relay (then `--relay-ports` is the bridge allowlist).
- Benchmarks: `python3 scripts/bench.py --bleed ./croc-bleed --croc /path/to/croc local|tunnel`.

## Ports and the live deployment
- Ports 9009–9014 are held by the **live production** processes
  (`/home/workspace/Services/croc-bleed/bin/croc-bleed` relay on 9009 + data 9010–9013, web on
  9014; its `--pass` is in `/home/workspace/Services/croc-bleed/relay.pass`, not `pass123`).
  Do not kill them. Run test instances elsewhere (relay 9509 + data 9510–9513, web 9514;
  E2E default base 19509) or launches die at bind with `TransferError.Io`.
- Production opentunnel uses its own XDG-isolated profile via
  `/home/workspace/Services/croc-bleed/opentunnel.sh` (`--profile croc-bleed`, config under
  `Services/croc-bleed/opentunnel/`). **Never run the real `opentunnel` in tests or with the
  default-XDG `croc-bleed` profile** — that collides with/creates a real tunnel. Test
  `setup --tunnel opentunnel` with a stub `opentunnel` on a prepended PATH dir and no
  `/usr/bin` fallback (note `/bin` is a symlink to `/usr/bin` on this host; for missing-binary
  cases use a PATH with only the stub-less dir / a stub that fails). `opentunnel` is a blind
  TLS tunnel exposing one TCP port per route, so the web UI (9014) works through it but the
  relay's five plain TCP ports (9009–9013) cannot be tunneled.
- The **public** site `https://send.cashlessconsumer.in` is NOT served from this repo: it runs
  on host `ocione` (systemd `croc-web`) with `--dist /opt/croc-bleed/webdist`. Publishing a
  webdist change means syncing the tree there (a backup is kept at
  `/opt/croc-bleed/webdist.0.0.4-backup`). The local production `web` on 127.0.0.1:9014 serves
  this repo's `webdist/` at runtime, so changing local `webdist/` updates only that instance.
  Never restart/kill the production processes; webdist is static files.
- **ProtectHome trap:** the ocione systemd units (`croc-web`/`croc-relay`, `User=croc`) use
  `ProtectHome=yes`, so `/home` is mode 000 to the service and `HOME=/home/croc` config path
  read fails with EACCES/ENOTDIR. Implicit default config loads must stay lenient
  (`Config.load_file_lenient` in `src/config.blood`, used via `load_config_file` in
  `src/main.blood`) and fall back to built-in defaults; explicit `--config`/`CROC_BLEED_CONFIG`
  stays strict. Never add a strict HOME read to startup.

## Layout and wire-exactness
- Modules in `src/`: crypto `bigint`/`ec`/`spake2`; wire `frame`/`message`/`wordlist`/
  `codephrase`; config `config`; `relay`; `client`; `web` (blood-web `web.http` + first-party
  `pkg/http` server: `http.StreamApp` layer + `Reactor`/`SocketTransport` loop + exact response
  serializer, plus raw `/ws` WebSocket-to-TCP bridge); `sitebuild` (Blood site shell builder);
  `main` (CLI). Tests are siblings `*_tests.blood` in `src/`.
- Web server architecture: HTTP/static/`/config.js`/`/healthz` run through `pkg/http` with a
  custom exact HTTP/1.1 response serializer; `/ws` keeps the old policy (allowlist + Origin
  check, relay keepalive ping stripping on relay→browser, frame-coherent forwarding, 64 KiB
  fragmentation, 25 s server pings, close codes, dial-before-101) behind a 64-worker raw-fd
  bridge queue (the SPA opens 5 concurrent WS channels). Admission is capped at 64 sessions
  atomically under `WsQueue` before dialing/101, slots release on every exit, and overflow
  gets `503` plain text (`websocket capacity exhausted\n`); stale pending upstreams are swept
  after 5 s (plus shutdown drain), idle workers block on a shared `Semaphore` wake (no polling),
  relay hosts resolve at startup, upstream dials are bounded 2 s non-blocking connects, and
  the reactor waits at most 100 ms per turn so shutdown/cancel promptly closes active
  bridges. Known `pkg/http` parser deviations: encoded-slash traversal targets (`%2f`) are
  rejected with 400 before routing (still rejected; old server returned 404), parser limits
  are `pkg/http` defaults (8 KiB head, 32 headers, 1 MiB body vs old 64 KiB), malformed heads
  / `OPTIONS *` / HTTP/1.0 upgrade attempts get `pkg/http` 426 responses, unknown methods
  get the parser's 501 instead of the old 405, and `check_head = Proceed` suppresses
  `100-continue`.
- Agent skill lives at the tracked path `skills/croc-bleed/SKILL.md` (symlinked to
  `/root/.config/opencode/skills/croc-bleed` on this host; `.opencode/` is gitignored).
- Wire-exactness beats idiomatic code; several things are asserted byte-for-byte in tests:
  - `spake2.blood` hand-builds the Go `pake` JSON: fixed key order plus Unicode subscripts
    (`Uᵤ`, `Xᵥ`, `Aα`, …) and explicit `null`s — expected strings live in `spake2_tests.blood`.
  - Control messages (`message.blood`) encode in field order `t,v,m,b,b2,n,f` with
    `omit_empty` and standard padded base64.
  - `client.blood` mirrors Go field names with `@std.Json(rename: "MachineID")` etc.; exact
    JSON is asserted in `client_tests.blood`. **Struct field order and renames are
    wire-significant — do not reorder or "tidy" them.**
  - Post-handshake control messages are raw-DEFLATE compressed (then AES-256-GCM when keyed);
    relay handshake frames are uncompressed.
- All crypto is `std.crypto`/`std.hash` except SPAKE2 curve math in `bigint`/`ec`.
- `/ws` bridge strips relay keepalive pings (`0x01` frames) on the relay→browser path
  (`src/web.blood`) — the official SPA cannot decode them and dies silently. Post-handshake
  responses/headers are asserted in `web_tests.blood`; keep exact response bytes intact.

## Reference and interop
- Official croc v11.7.5 Go sources + binary at `/tmp/opencode/croc-ref/` (tmp; re-fetch per
  the `CONTRACT.md` header if missing). Test vectors: `CONTRACT.md`.
- Official croc receive syntax is `croc [flags] <code>`, not `croc receive <code>`.
- Official Go **senders** must use `--transport relay`: their local-relay offers bypass the
  bridge allowlist.
- Browser flow: the SPA needs a human accept ("Review the incoming files" → "Download
  files"); the E2E script stubs `showDirectoryPicker` to force its auto-download fallback.
  Browser-send shows the code only after clicking "Send file".

## webdist / site / blog / docs / brand
- `webdist/` (tracked, read at runtime, partly generated) — regeneration order matters:
  `python3 scripts/mirror_webdist.py` → `scripts/build_blog.py` → `scripts/build_site.py`.
  `mirror_webdist.py` **deletes `webdist/`** (`shutil.rmtree`) unless `--no-clean`, needs
  network, and caches the upstream binary in `/tmp/opencode/croc-web-ref`; `build_site.py`
  requires `webdist/app/index.html` and writes `webdist/index.html`, `default.txt` and the
  rebranded `webdist/app/index.html` (idempotent; byte-identical output).
- `scripts/build_site.py` is now a thin wrapper running
  `blood run croc_bleed.sitebuild.main -- <ROOT>`; the logic lives in `src/sitebuild.blood`
  and uses blood-web `web.build.Site` (`add_html` static Tier 0 for landing `/` and branded
  `/app/` shell, `add_raw` for `default.txt` + patched hashed SPA entry bundle; `clean=false`,
  `prune=false`, all `emit_*` false; version chip from `package.blood` linked to the GitHub
  release tag in git checkouts, plain span fallback outside git, never HEAD sha). Hybrid
  policy: the official React/Vite SPA shell, engine worker,
  Go SSH WASM/xterm, blog (`scripts/build_blog.py`, still Python) and `brand/` tree remain
  static assets; a full Blood SPA is gated on blood-web browser capabilities.
- `mirror_webdist.py` writes its own `robots.txt` (Sitemap → send.cashlessconsumer.in);
  do **not** copy upstream's (it points its Sitemap at getcroc.com).
- `/app/` croc-bleed identity is applied by `build_site.py`/`src/sitebuild.blood` after mirror,
  never by hand-editing generated `webdist/`: head meta/OG/Twitter + WebApplication JSON-LD,
  brandbar/CSS/JS, and
  the SPA JS bundle (shared site config, product link labels/targets, UI credit links). The
  patched entry bundle is written under a new `index-<sha256[:8]>.js` name and all references
  (including cross-asset imports) are rewritten, so don't pin `index-CTgwbaMc.js` anywhere.
- `webdist/brand/` is NOT produced by any generator: copy `brand/` into `webdist/brand` when
  regenerating or the `/brand/*` assets vanish. Regenerate in a copy (not in place — prod
  serves the tree and mirror rmtree's it), validate, then swap.
- Blog: author `blog/posts/*.md`, then `build_blog.py` → `webdist/blog/`.
- `docs/` is the hand-edited GitHub Pages site (no build script; `site/index.html` is the
  source for the branded landing).
- Brand assets in `brand/`: regenerate PNGs with `bash brand/render.sh`; rules in
  `brand/README.md`.

## Tags and releases
- Pushing a `v*` tag triggers `release.yml` (linux-x64/arm64, macos-arm64, windows-x64 +
  `SHA256SUMS.txt`); `ci.yml` runs on pushes to `main` and on PRs.
- Tag numbers are **not** chronological: `v0.1.0` is an annotated tag on an older commit
  (2026-12-31, Windows PATH fix) that is an ancestor of `main`; `v0.0.6` (2027-01-01) was
  the initial release; `v0.0.7` was the ProtectHome config hotfix; `v0.0.8` is HEAD, the
  blood-web migration release matching `package.blood` version `0.0.8`. Check
  `git for-each-ref refs/tags` before tagging or bumping the version.

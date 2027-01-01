# croc-bleed

Clean-room Blood implementation of the `croc` v11.7.5 wire protocol. Single Blood
package (`package.blood`, namespace `croc_bleed`), entry `croc_bleed.main` → CLI
subcommands `relay` / `send` / `receive` / `web`.

## Read first
- `CONTRACT.md` — the implementation contract: wire/protocol constants, exact JSON
  key names and order, per-module specs. Any protocol question is answered there.
- `README.md` — feature status, verified interop, current limitations.
- Blood skill at `/home/workspace/Skills/blood/SKILL.md`; `blood guide` for syntax/laws,
  `blood guide std` for typed stdlib, `blood guide list` for all topics.

## Commands
- Inner loop: `blood test`; finish gate: `blood check && blood lint` (CI runs all three
  plus a build). `blood check` and `blood test` auto-sync disk.
- Single test: `blood test -k <substring>` (add `--exact` for the full name).
- Parallel agents/lanes must each use their own store:
  `blood --db /tmp/opencode/blood-db-<lane> check|test` — otherwise they contend on `.blood/store`.
- Build: `blood build croc_bleed.main -o croc-bleed` (add `--release` for optimized; needs clang/lld).
- Releases: pushing a `v*` tag triggers release.yml (linux-x64/arm64, macos-arm64, windows-x64 + SHA256SUMS).
- Ports 9009–9014 are occupied by the live production deployment
  (`/home/workspace/Services/croc-bleed/bin/croc-bleed`, its own `--pass`, not `pass123`).
  Run test instances on other ports (e.g. relay 9509 + data 9510–9513, web 9514) or launches
  die at bind with `TransferError.Io`.
- Browser↔CLI interoperability works in both directions (verified 2027-01-01):
  `python3 scripts/e2e_web_cli.py --bin <built binary> [--base-port 19509] [--croc-bin /path/to/croc]`
  runs headless-Chromium E2E on fresh ports with random codes. Things that made it work:
  frame-coherent WS forwarding, relay pings stripped on the relay→browser path (the SPA
  cannot decode them), and relay ST_WAIT EOF detection (room cleanup — that edit sits in
  relay.blood alongside the parallel task's uncommitted work). Browser flow notes: the SPA
  waits for a human accept ("Review the incoming files" → "Download files"); in headless
  runs stub `showDirectoryPicker` to undefined so it uses its auto-download fallback;
  browser-send shows the code only after clicking "Send file"; GO senders need
  `--transport relay` (their local-relay offers bypass the bridge allowlist).

## Layout
- Sources live in `src/` (`src:` in `package.blood`; manifest stays at the root). Modules:
  crypto `bigint`/`ec`/`spake2`; wire `frame`/`message`/`wordlist`/`codephrase`; `relay`;
  `client`; `web` (HTTP + `/ws` WebSocket-to-TCP bridge); `main` is the CLI entry. Tests
  are siblings `*_tests.blood` inside `src/`; `package.blood` stays at the root.
- All crypto comes from `std.crypto`/`std.hash` except SPAKE2 curve math, hand-rolled in
  `bigint`/`ec`. Wire-exactness beats idiomatic code: exact PAKE JSON key order and
  Unicode subscripts, deflate on every post-handshake control message, relay handshake
  frames uncompressed.

## Reference & interop
- Official croc v11.7.5 Go sources and binary vendored at `/tmp/opencode/croc-ref/`
  (tmp dir — re-fetch per `CONTRACT.md` header if missing). Test vectors: see `CONTRACT.md`.
- Official croc receive syntax is `croc [flags] <code>`, not `croc receive <code>`.

## webdist / site / blog
- `webdist/` is read at runtime by `croc-bleed web` (not embedded): upstream croc-web
  v11.7.5 mirror plus generated pages, so it is partly generated, not pristine upstream.
- Regeneration order matters: `python3 scripts/mirror_webdist.py` → `scripts/build_blog.py`
  → `scripts/build_site.py` (the last writes the branded `webdist/index.html`,
  `default.txt`, and rebrands `webdist/app/index.html`; needs `webdist/app/` to exist).
- Blog: author in `blog/posts/*.md`, then `build_blog.py` → `webdist/blog/`.
- `docs/` is the static GitHub Pages site — hand-edited HTML, no build script.
- Brand assets in `brand/`: regenerate PNGs with `bash brand/render.sh`; palette rules in `brand/README.md`.

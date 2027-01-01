---
name: croc-bleed
description: 'Use croc-bleed to send or receive files end-to-end encrypted over the croc wire protocol, install or build the binary, set up a public getcroc.com relay or a self-hosted croc-bleed relay, publish the web UI through opentunnel, or manage croc-bleed config (--config, config show/set/get, CROC_BLEED_RELAY/CROC_BLEED_PASS). Triggers: croc-bleed, send file with croc-bleed, receive file with croc-bleed, set up croc-bleed relay, public vs own relay, getcroc relay, opentunnel route, croc-bleed config.'
metadata:
  tags: croc-bleed, file-transfer, croc, blood, relay, opentunnel, config
---

# croc-bleed

croc-bleed is a clean-room pure-Blood implementation of the `croc` v11.7.5 wire protocol:
one small native binary with subcommands `relay`, `web`, `send` / `recv` (`receive`),
`config`, `setup`. It interoperates with official `croc` v11.7.5.

> **Crypto warning:** Blood's crypto is early pre-alpha and unaudited; do not treat it as
> production-grade for sensitive data. **PQC is not supported:** classical SPAKE2 v2 only, no
> `pqpake` / ML-KEM. Official peers forced to `--pake pq` or `--confirm` cannot interoperate.

> **Protocol limits:** single regular files and croc text messages (`send --text`). No folders,
> symlinks, bundles, resume ranges, stored transfers (`store.enabled=false`), SAS
> confirmation, or PQC.

## Get the binary

1. Prebuilt releases (Linux x64 / arm64, macOS arm64, Windows x64 + `SHA256SUMS.txt`):
   https://github.com/LogicIncZo/croc-bleed/releases
2. Or build from a checkout (needs `blood` 0.0.30 + clang/lld, plus network or a warmed
   package cache on first build: `package.blood`/`package.lock` pin blood-web's `web.build`/
   `web.http` git rev and Blood's `http`/`tls` packages):
   `blood build croc_bleed.main -o croc-bleed`
3. `croc-bleed web` needs the `webdist/` directory at runtime (default `web_dist` is the relative
   path `webdist`). It is in the repo checkout; if running from elsewhere use `--dist
   /path/to/checkout/webdist` or set `web_dist` in config.

## Setup decision flow (ask the user ONE question)

Before configuring, ask the user to choose:

- **Default public relay** — `1.getcroc.com:9009`, zero infrastructure, works for CLI
  transfers immediately with any peer using the same code and pass. Choose this unless the user
  wants to self-host.
- **Own relay** — self-hosted `croc-bleed relay` on this machine, optionally publishing the web
  UI through an `opentunnel` TLS tunnel. Choose this for data sovereignty / custom pass.

Always pass `--json` to `setup` and parse the JSON instead of the human text. `setup` only
writes the config file; it does **not** start `relay` or `web`.

### Option A — public relay (default)

```sh
croc-bleed setup --relay public --json
```

Writes default public config (`relay` = `1.getcroc.com:9009`, `pass` = `pass123`,
`relay_mode` = `public`; existing pass / `web_*` keys preserved). For CLI transfers nothing else
needs to run. Tell the user the pass is the shared default `pass123` unless they set `--pass`.

### Option B — own relay

Generate a strong pass first (e.g. `openssl rand -hex 16`) and pass it explicitly; without
`--pass`, setup keeps the existing config pass or falls back to `pass123`.

```sh
PASS=$(openssl rand -hex 16)

# Local/self-hosted only (no public web tunnel)
croc-bleed setup --relay own --pass "$PASS" \
  --web-dist /abs/path/to/checkout/webdist --json

# Own relay + public web UI via opentunnel
croc-bleed setup --relay own --pass "$PASS" \
  --web-dist /abs/path/to/checkout/webdist \
  --tunnel opentunnel --profile my-croc-profile --json
```

`setup --relay own` sets `relay` to `127.0.0.1:<port>` (default `127.0.0.1:9009`), `relay_mode`
to `own`, and `bind` / `port` / `data_ports` (defaults `127.0.0.1`, `9009`,
`9010,9011,9012,9013`). `--bind`, `--port`, `--data-ports` are **rejected** with
`--relay public` (usage error). `setup` edits the existing config file; keys it does not manage
(such as `web_relays`) are preserved.

With `--tunnel opentunnel`, setup runs:

```sh
opentunnel --profile <profile> route add @ <web-bind HOST:PORT>
opentunnel --profile <profile> status
```

parses the `Hostname:` line from `status`, and writes `web_public` to that hostname. If
`opentunnel` is missing or either command fails, setup exits 1 and **does not write config**.

`--json` output keys: `config_path`, `relay`, `pass`, `bind`, `port`, `data_ports` (array),
`web_bind`, `web_public`, `web_dist`, `web_relays` (array), `relay_mode`, and `tunnel_host`
(present only when `--tunnel opentunnel` succeeded).

Then start the servers (background them with the user's process manager / `&`; keep logs):

```sh
# from the checkout dir if web_dist is the default relative "webdist"
croc-bleed relay &
croc-bleed web --dist /abs/path/to/checkout/webdist &
```

- `relay` listens on `bind:port` plus data ports `9010–9013` (TCP).
- `web` listens on `web_bind` (default `127.0.0.1:9014`) and bridges `/ws` to the local relay.
- Firewall: for direct CLI peers expose TCP `9009–9013` (control + data). For browser-only
  access through opentunnel, only the tunnel's HTTPS edge is public and ports `9009–9014` can
  stay on loopback.
- `setup` does not start or restart anything; after changing config, restart `relay` / `web`
  if they were already running.

## Web UI through opentunnel (and the protocol limitation)

`opentunnel` is a blind TLS tunnel that exposes **one TCP port per route** under a random
`<host>.opentunnel.xyz` HTTPS hostname (route name `@` = the hostname root). For croc-bleed,
route `@` → `127.0.0.1:9014` exposes the web server. Browsers use HTTPS `/ws`, which the web
server bridges to the local relay (`127.0.0.1:9009`) — so browser ↔ CLI transfers work through
the tunnel, including CLI peers that talk to the local relay on loopback.

**Limitation:** the croc relay wire protocol is plain TCP on control port 9009 plus data ports
9010–9013. A single-port TLS tunnel cannot carry those five plain TCP ports. So a remote CLI
peer cannot connect to your relay through the opentunnel hostname; direct CLI pairs must use
the default public relay `1.getcroc.com:9009`, or a relay whose ports are actually reachable
(LAN / port-forward). Own-relay + opentunnel serves the web UI publicly and CLI transfers
locally (or to browser users).

Useful opentunnel commands (always pass the same `--profile`):

```sh
opentunnel --profile <profile> status          # shows Hostname:, routes, connection
opentunnel --profile <profile> up              # connect / keep service running
opentunnel --profile <profile> down            # stop the service
opentunnel --profile <profile> route list
opentunnel --profile <profile> route add @ 127.0.0.1:9014   # add/replace route, brings tunnel up
opentunnel --profile <profile> route remove @
opentunnel --profile <profile> delete --yes    # CAUTION: deletes the tunnel and its hostname for good
```

**Never reuse another service's production profile** (for example, don't use a profile owned by
a live service or run the default-XDG `croc-bleed` profile if it belongs to a production
deployment). Use a dedicated `--profile` (and pass it to both `setup --profile` and
`opentunnel`). Never run `opentunnel delete` unless the user explicitly wants to lose the
hostname.

## Config reference

Config file resolution (first match):

1. `--config PATH` (flag; also accepted by `relay`, `web`, `send`, `receive`, `config`, `setup`)
2. `CROC_BLEED_CONFIG` env var
3. `$XDG_CONFIG_HOME/croc-bleed/config.json`
4. `$HOME/.config/croc-bleed/config.json`

A missing file means built-in defaults; the file stores only explicitly set keys as JSON.
If the implicit default config path cannot be read (e.g. an inaccessible HOME under a hardened
systemd unit), croc-bleed falls back to defaults; an explicit `--config`/`CROC_BLEED_CONFIG`
that is unreadable is an error.
Config file keys, defaults, and accepted forms:

| key | default | notes |
|---|---|---|
| `relay` | `1.getcroc.com:9009` | `HOST:PORT` (bracketed IPv6 `[::1]:9009` accepted), non-zero port |
| `pass` | `pass123` | shared relay password |
| `bind` | `127.0.0.1` | relay bind host (own only) |
| `port` | `9009` | relay control port (`1..65535`) |
| `data_ports` | `[9010,9011,9012,9013]` | non-empty port array |
| `web_bind` | `127.0.0.1:9014` | web listen `HOST:PORT` |
| `web_public` | `localhost:5173` | displayed/used public `HOST[:PORT]` |
| `web_dist` | `webdist` | static assets dir |
| `web_relays` | (unset; derived from `relay`) | optional list of relay `HOST:PORT` (bracketed IPv6 accepted) |
| `relay_mode` | `public` | informational: `public` or `own` |

Precedence for effective values:

- CLI flag (`--relay`, `--pass`, `--bind`, ...) beats everything.
- Env `CROC_BLEED_RELAY` overrides `relay`, `CROC_BLEED_PASS` overrides `pass` (these two
  only; other keys have no env override).
- Config file values override built-in defaults.
- `--config PATH` > `CROC_BLEED_CONFIG` > XDG > HOME for locating the file.

Config CLI:

```sh
croc-bleed config path [--config PATH]              # print resolved config file path
croc-bleed config show [--config PATH]              # effective config as pretty JSON (all keys)
croc-bleed config get KEY [--config PATH]           # effective value (env applied)
croc-bleed config set KEY VALUE [--config PATH]     # validate, persist, print "KEY = VALUE"
croc-bleed config unset KEY [--config PATH]         # remove key from file; prints "KEY unset"
croc-bleed config reset [--config PATH]             # delete config file (missing is OK)
```

Notes:
- `config show` / `get` reflect file + env (`CROC_BLEED_RELAY`/`CROC_BLEED_PASS`); `set` writes
  the canonicalized value to the config file (it does not override env at runtime).
- `config set web_relays host1:9009,host2:9009` accepts a comma-separated relay list;
  `data_ports` accepts comma-separated ports.
- `config reset` removes the file; subsequent runs use defaults.
- Invalid JSON, unknown keys, or bad values exit 1 with `croc-bleed: ...` on stderr.

## Sending and receiving (agent recipe)

All flags accept `--flag VALUE` or `--flag=VALUE`. `send` and `receive` print the transfer
details on stdout before waiting; `receive` writes into the current working directory unless
`--out DIR` is given (DIR and missing parents are created; containment is lexical — a
pre-placed symlinked directory component aborts the receive instead of being followed).
`--relay`/config relay addresses accept bracketed IPv6 literals like `[::1]:9009`.

Sending (sender blocks until a receiver connects):

```sh
croc-bleed send --code word-one-two /path/to/file.bin

# Text message (wire-exact croc SendingText offer; no file arguments allowed)
croc-bleed send --code word-one-two --text "hello from croc-bleed"
```

stdout lines (parse these):

```
Code: word-one-two
Relay: 1.getcroc.com:9009
Pass: pass123
```

- Omit `--code` to let croc-bleed generate a 3-word lowercase hyphenated code.
- Always show the user the **Code**, **Relay**, and **Pass** (or pass `--relay` / `--pass`
  explicitly; config/env apply automatically).
- Run `send` in the background/terminal for the duration of the wait; it exits after the
  receiver finishes.

Receiving:

```sh
mkdir -p /path/to/dest && cd /path/to/dest
croc-bleed receive word-one-two
# also accepted: croc-bleed receive --code word-one-two

# Write under another directory (created if missing), collision policy:
croc-bleed receive --out /path/to/dest word-one-two
croc-bleed receive --overwrite word-one-two   # default: atomic overwrite
croc-bleed receive --rename word-one-two      # pick lowest free "name (n).ext"
```

Use `--code` / positional code exactly as given; codes are 3-word lowercase hyphenated (4-word
and legacy ≥6-char strings are also accepted by the parser). Files land in the current
directory or `--out DIR`; path traversal is rejected. Containment is lexical: a pre-placed
symlinked directory component inside the destination aborts the transfer (`BadPath`) instead of
being followed.
`--overwrite` and `--rename` together are a usage error (exit 2). `receive` fails if the relay
is unreachable or pass mismatches. A croc text message (`SendingText`) prints the exact payload
to stdout and leaves no file behind.

With non-default config:

```sh
croc-bleed send --config /path/to/config.json --relay HOST:PORT --pass PASS --code word-one-two file.bin
croc-bleed receive --config /path/to/config.json word-one-two
```

## Safety rules

- **Never kill processes listening on ports 9009–9014 on a host that runs production
  croc-bleed** (live relay + web); test instances must use other ports (e.g. 9509–9514).
- Do not run `setup --tunnel opentunnel` with a profile that belongs to a live/production
  deployment; the default profile name for croc-bleed is `croc-bleed`, and production may use
  an XDG-isolated profile. Prefer a user-approved unique profile and check `opentunnel --profile
  NAME status` first.
- Do not run `opentunnel delete` or `--yes` variants without explicit user confirmation.
- Never overwrite or delete an existing user config you did not inspect; read `config show`
  and `config path` first.
- Do not put real secrets in examples; generate or ask for the relay password, and avoid
  echoing it into logs where the user might not expect it.
- Only regular file transfers and text messages are supported: reject
  folders/symlinks/bundles/resume/PQC requests rather than trying workarounds.

# croc-bleed implementation contract

Target: clean-room, wire-compatible subset of `schollz/croc` v11.7.5 in Blood 0.0.30.
All files are `namespace croc_bleed` unless noted; all `.blood` sources live under `src/`
(`package.blood` sets `src: "src"`, manifest stays at the root). `package.blood` also pins
external Blood deps (`web.build`, `web.http` from blood-web, plus Blood `http`/`tls`);
`package.lock` pins the transitive graph, so building needs network or a warmed cache.
Reference sources are vendored under
`/tmp/opencode/croc-ref/` (`pake/pake.go`, `siec/siec.go`, `web/pake.ts`, `vectors.txt`)
and the official binary is `/tmp/opencode/croc-ref/croc`.

## Blood workflow
- Read `/home/workspace/Skills/blood/SKILL.md` first; `blood guide language`, `blood guide std`, `blood guide effects` as needed.
- Use `blood --db /tmp/opencode/blood-db-<lane> check` and `blood --db /tmp/opencode/blood-db-<lane> test` so parallel lanes do not contend on `.blood/store`.
- Inner loop: `blood test`; finish gate: `blood check`, `blood lint`.

## File ownership (lane A)
`bigint.blood`, `ec.blood`, `spake2.blood`, `spake2_tests.blood`

### bigint.blood
```blood
pub struct Big { limbs: Vec<u64> } // little-endian base 2^64, normalized: no trailing zero limbs, zero = []
pub fn Big.zero() -> Big
pub fn Big.from_u64(n: u64) -> Big
pub fn Big.from_be(bytes: [u8]) -> Big
pub fn Big.to_be(b: Big) -> Vec<u8>       // minimal big-endian; zero -> []
pub fn Big.to_dec(b: Big) -> str
pub fn Big.from_dec(s: str) -> Big        // decimal digits only; traps on bad input
pub fn Big.is_zero(b: Big) -> bool
pub fn Big.cmp(a: Big, b: Big) -> Ordering
pub fn Big.add(a: Big, b: Big) -> Big
pub fn Big.sub(a: Big, b: Big) -> Big     // requires a >= b
pub fn Big.mul(a: Big, b: Big) -> Big
pub fn Big.divmod(a: Big, b: Big) -> (Big, Big) // requires b != 0
pub fn Big.mod(a: Big, m: Big) -> Big
pub fn Big.mod_add(a: Big, b: Big, m: Big) -> Big
pub fn Big.mod_sub(a: Big, b: Big, m: Big) -> Big
pub fn Big.mod_mul(a: Big, b: Big, m: Big) -> Big
pub fn Big.mod_inv(a: Big, m: Big) -> Big  // extended Euclid; a coprime to m
```

### ec.blood
```blood
pub struct Curve { p: Big, n: Big, a: Big, b: Big, gx: Big, gy: Big, ux: Big, uy: Big, vx: Big, vy: Big, name: str }
pub fn Curve.by_name(name: str) -> Option<Curve>  // "p384", "siec"
pub struct Point { x: Big, y: Big, inf: bool }
pub fn Point.add(c: Curve, p: Point, q: Point) -> Point
pub fn Point.neg(c: Curve, p: Point) -> Point
pub fn Point.scalar(c: Curve, p: Point, k: Big) -> Point
pub fn Point.on_curve(c: Curve, p: Point) -> bool
```
Curve parameters: see `/tmp/opencode/croc-ref/pake/pake.go` (`initCurve`), `/tmp/opencode/croc-ref/siec/siec.go`, and Go `crypto/elliptic.P384().Params()`.
Both curves are short Weierstrass `y^2 = x^3 + a*x + b (mod p)`, `a = p-3` for P-384, `a = 0, b = 19` for SIEC255.

### spake2.blood
```blood
pub struct PakeState {
    curve: Curve,
    role: u8,
    pw: Vec<u8>,
    id_a: Vec<u8>,
    id_b: Vec<u8>,
    with_ids: bool,
    secret: Big,     // alpha; random in [1, n) unless injected for tests
    x: Point,
    y: Point,
}
pub fn PakeState.init(curve: str, pw: [u8], role: u8, id_a: [u8], id_b: [u8], with_ids: bool, alpha: Option<Big>) -> PakeState
pub fn PakeState.public_bytes(s: PakeState) -> str
pub fn PakeState.update(s: PakeState, peer_json: str) -> PakeState  // parses Role/Uᵤ/Uᵥ/Vᵤ/Vᵥ/Xᵤ/Xᵥ/Yᵤ/Yᵥ decimal ints
pub fn PakeState.session_key(s: PakeState) -> Vec<u8>
```
- role 0 = party A (receiver / relay client), role 1 = party B (sender / relay server).
- `public_bytes`: exact JSON with keys in order `Role,Uᵤ,Uᵥ,Vᵤ,Vᵥ,Xᵤ,Xᵥ,Yᵤ,Yᵥ,P,Pw,Vpwᵤ,Vpwᵥ,Upwᵤ,Upwᵥ,Aα,Aαᵤ,Aαᵥ,Zᵤ,Zᵥ,K`; public coordinates decimal integers (or `null`), private keys `null`. Note Unicode subscripts `ᵤ` (U+1D64), `ᵥ` (U+1D65), `α` (U+03B1). Fixed U,V from curve config; X set when role 0 at init, Y set when role 1 after update.
- Role 0 init: `X = u*pw + alpha*G`. Role 1 init: no X.
- Role 1 update(q): verify Role==0 and q.X on curve; `X=q.X`; `Y = v*pw + alpha*G`; `Z = alpha*(X - u*pw)`.
- Role 0 update(q): verify Role==1 and q.Y on curve; `Y=q.Y`; `Z = alpha*(Y - v*pw)`.
- Negation for Weierstrass: `(x, -y mod p)`; point subtraction = add(neg).
- `session_key`: if `with_ids`, `SHA256(frame(domain, pw, id_a, id_b, curve.name, be(Xu),be(Xv),be(Yu),be(Yv),be(Zu),be(Zv)))` where `frame` prefixes each field with u64 LE length and `domain = "github.com/schollz/pake/v3/identity-bound-session-key/v1"`; else `SHA256(pw || be(Xu) || be(Xv) || be(Yu) || be(Yv) || be(Zu) || be(Zv))`. `be(0) = []`.
- Deterministic test vectors for both `siec` (pw `[1,2,3]`, no IDs, alphaA=`0b`*32, alphaB=`17`*32) and `p384` (pw `"word-two"`, identity-bound with room `0123...cdef`, purpose `peer-transfer`, idA/idB per `frame("croc/spake2/participant/v2", u64le(2), purpose, room, "receiver"|"sender")`, alphaA=`0b`*48, alphaB=`17`*48) are in `/tmp/opencode/pake-vectors/vectors.txt`. Tests must assert exact `public_bytes` X/Y and `session_key` hex against them.

## File ownership (lane B)
`frame.blood`, `message.blood`, `codephrase.blood`, `wordlist.blood`, `relay.blood`, `relay_tests.blood`

### frame.blood
```blood
pub fn Frame.encode(payload: [u8]) -> Vec<u8>   // "croc" + u32 LE length + payload; max 64 MiB
pub fn Frame.read(fd: std.os.Fd, mut buf: std.bytes.Bytes) -> Vec<u8> fails { FrameError } // returns payload, skipping 1-byte 0x01 keepalives; EOF -> error
pub fn Frame.write(fd: std.os.Fd, payload: [u8]) -> () fails { std.os.Errno }
```
`Frame.read` must read exact 4-byte magic + 4-byte LE length + length bytes from the fd, handling short reads and EOF (0 bytes at frame boundary = clean EOF error). `0x01` single-byte keepalive frames are skipped.

### message.blood
```blood
pub struct Message { t: str, v: u64 = 0, m: str = "", b: Vec<u8> = [], b2: Vec<u8> = [], n: u64 = 0, f: Vec<str> = [] }
```
JSON keys are `t,v,m,b,b2,n,f`; `b` and `b2` are standard base64 with padding, omitted when empty (omitempty semantics). Use `@derive(std.Json)` plus conversion to/from base64 strings, or hand-roll encode/decode using `std.json` Cursor. Provide:
```blood
pub fn Message.encode(msg: Message) -> str
pub fn Message.decode(text: str) -> Message fails { MessageError }
pub fn Frame.send_msg(fd: std.os.Fd, key: Option<[u8; 32]>, msg: Message) -> () fails { std.os.Errno, FrameError, ... } // raw DEFLATE compress -> optional AES-256-GCM seal (random 12-byte nonce prefix) -> croc frame; nonce12 = key.unwrap or zeros for unencrypted
pub fn Frame.recv_msg(fd: std.os.Fd, key: Option<[u8; 32]>) -> Message fails { ... } // inverse, decompress raw deflate
```
Every control message is raw-DEFLATE compressed **even when unencrypted**; encrypted = `nonce12 || ciphertext || tag16`, no AAD. `pake` / `pake-confirm` frames are unencrypted (key `.None`) but still deflated. Uncompressed control limit 64 MiB.

### codephrase.blood + wordlist.blood
```blood
pub fn Room.from_code(code: str) -> str   // 64 lowercase hex chars = hex(SHA256(selector + "croc"))
pub fn Pass.from_code(code: str) -> str   // passphrase bytes for PAKE
pub fn Code.generate(random: [u8]) -> str // 3 words from 7223-word google-english-no-swears list (use std.rand.below(7223) or provided random)
pub fn Code.relay_index(code: str, relay_count: u64) -> u64 // be(SHA256(code)) mod relay_count
```
Parse: exactly 3 lowercase words -> selector = w0, pass = w1 + "-" + w2. 4 lowercase words -> selector = w0+"-"+w1, pass = w2+"-"+w3. Else >=6 chars -> selector = code[:4], pass = code[5:].
Wordlist: fetch `https://raw.githubusercontent.com/schollz/croc/v11.7.5/src/codephrase/wordlists/google-english-no-swears.txt` and embed as `pub const WORDS: str = "..."` (one word per line, 7223 words, SHA256 b407eaf72beeecb8d51a234492c132688fdd562128d9bf2405199e1c50aef2c3).

### relay.blood
```blood
pub fn Relay.serve(host: str, control_port: u16, data_ports: Vec<u16>, password: str) -> () needs { ... } fails { ... }
pub fn Relay.client_handshake(fd: std.os.Fd, password: str, room: str, banner: str) -> Vec<str> fails { ... } // returns peer addr + capability fields; implements client side of handshake
```
Relay server behavior (v11.7.5):
- Control port (default 9009), data ports from `data_ports` (default 9010..9013). Banner = comma-joined data ports.
- On each incoming TCP connection (control or data), spawn/serve handshake:
  1. read frame; if payload == `"ping"` -> write frame `"pong"` and close.
  2. parse PAKE JSON (role 0), `PakeState.init("siec", [1,2,3], 1, ..., false, None)`, `PakeState.update(peer_json)` -> role=1 message; write frame(role1 public bytes).
  3. `strongKey = SHA256([1,2,3] || be(Xu)||be(Xv)||be(Yu)||be(Yv)||be(Zu)||be(Zv))`; generate 8-byte salt; `key = PBKDF2-HMAC-SHA256(strongKey, salt, 100, 32)`; write frame(salt); decrypt next frame with AES-256-GCM(key, nonce12, no AAD) -> expected `password`. If mismatch write encrypted `"bad password"` and close.
  4. write encrypted `banner + "|||" + peerAddr` (peerAddr = remote addr text, e.g. `127.0.0.1:54321`).
  5. decrypt next frame -> `room`. If room already has 2 members, write encrypted `"room full"` and close; if first, register and wait for second; if second, register, write encrypted `"ok"` to both and raw-pipe the two sockets bidirectionally until EOF.
  6. While waiting for a peer, send frame(`[0x01]`) every ~1s as keepalive.
- Relay server must handle control and data rooms concurrently. Blood has structured concurrency (`fork`, `std.sys.Waker`, `std.thread`? check `blood guide concurrency`); if blocking threads are unavailable, use a simple event loop with nonblocking sockets or processes. Verify what Blood offers before choosing.
- `Relay.client_handshake` is client role 0: init siec PAKE, send public bytes frame, receive role 1 bytes, derive strongKey, read salt, PBKDF2 key, encrypt password frame, read encrypted banner|||peerAddr, encrypt room frame, read encrypted status (`ok`/`room full`/`bad password`), return split banner fields.

Note: relay handshake frames are NOT compressed. Only post-handshake control messages go through `Frame.send_msg`/`recv_msg`.

## File ownership (lane C, started after lanes A & B)
`client.blood`, `main.blood`, `client_tests.blood`
- Peer SPAKE2 v2 (p384, identity-bound, role 0 = receiver, role 1 = sender), key schedule HKDF-SHA256(96) with transcript framing, confirm tags HMAC-SHA256.
- `externalip` exchange, `fileinfo`, `recipientready`, chunk transfer over data rooms, close/finished, XXH64 verification, raw deflate compression flag.
- CLI: `croc-bleed relay`, `croc-bleed send <files...>`, `croc-bleed receive <code>`, `croc-bleed --code ...`, `--relay host:port`, `--pass`.

## Protocol constants
- Frame magic `"croc"`, u32 LE length, max payload 64 MiB.
- Chunk plaintext = u64 LE absolute file offset + data (1..32768 bytes), optional raw deflate, AES-256-GCM, croc frame.
- Default relay port 9009; data ports 9010..9013; relay pass `pass123`.
- Control JSON fields: `t,v,m,b,b2,n,f` (`b`/`b2` std base64 with padding).
- `pake` message: `v:2`, receiver sends `b:A_bytes, b2:"p384", f:[]`; sender sends `b:B_bytes, b2:salt32, f:[]`. Empty `f` disables PQ/SAS/extensions -> official peers fall back to legacy SPAKE2 v2.
- `pake-confirm {v:2, b:tag}`: receiver sends HMAC(confirmKeyA, transcript), sender verifies then sends HMAC(confirmKeyB, transcript).
- `transcript = frame("croc/spake2/channel/v2", u64le(2), "peer-transfer", room, "p384", idA, idB, A_bytes, B_bytes, salt)`; HKDF-SHA256(ikm=SessionKey, salt, info=transcript, 96) -> trafficKey[0:32], confirmKeyA[32:64], confirmKeyB[64:96].
- `externalip` (legacy, mandatory): receiver -> `externalip {m:<relay peerAddr>, b:<sender pake bytes>}`, sender -> `externalip {m:<sender peerAddr>}`.
- `fileinfo {b: base64(JSON SenderInfo)}` where `SenderInfo` uses Go field names (e.g. `MachineID`, `TotalNumberFolders`, `Ask`, `SendingText`, `NoCompress`, `HashAlgorithm`, `ReconnectVersion`, `Features`); `Files` array of `FileInfo` with JSON tags `n,fr,fs,h,s,m,c,e,sy,md,tf,ig,p`.
- Text message (`send --text TEXT`): `SenderInfo.SendingText=true`, `TotalNumberFolders=0`, no empty folders, and exactly one `FileInfo` with `FolderRemote` `./` (receiver normalizes to `.`), `Name` starting `croc-stdin-`, `Size` = UTF-8 byte length (1..1 MiB), `Hash` = XXH64, `Mode` = 384 (Go `os.CreateTemp` 0600), `Prepared=true`, no symlink/archive flags. The payload bytes are the CLI text itself. Official croc v11.7.5 uses a random `croc-stdin-<n>` sender name and its receiver renames to its own random `croc-stdin-` artifact, prints the bytes to stdout with no added newline, then deletes it; croc-bleed prints the verified payload to stdout without creating a final file.
- `recipientready {b: base64(JSON RemoteFileRequest{CurrentFileChunkRanges, FilesToTransferCurrentNum, MachineID, ReconnectVersion, Features})}`.
- End: receiver sends `finished`, sender echoes `finished`; `close-sender` / `close-recipient` per file; `error {m:...}` aborts.

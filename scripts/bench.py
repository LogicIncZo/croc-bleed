#!/usr/bin/env python3
"""Benchmark croc-bleed vs official croc: clients x relays.

Modes:
  local  - starts each relay locally on fresh ports (client x relay matrix)
  tunnel - uses an already-running relay at --relay (e.g. an SSH tunnel to a
           remote VM; start the relay there with the default banner ports)

Reports, per combo: per-iteration throughput for a big random file and wall
time for a 4 KiB file (a proxy for handshake + round-trip latency).

Usage:
  python3 scripts/bench.py --bleed ./croc-bleed --croc /path/to/croc local
  python3 scripts/bench.py --bleed ./croc-bleed --croc /path/to/croc tunnel --relay 127.0.0.2:9009
"""
import argparse, os, random, shutil, subprocess, sys, tempfile, time
from pathlib import Path

PASS = "pass123"
WORDS = ("alpha bravo charlie delta echo foxtrot golf hotel india juliet "
         "kilo lima mike november oscar papa quebec romeo sierra tango").split()
WORK = Path(tempfile.gettempdir()) / "croc-bench"


def code3() -> str:
    return "-".join(random.sample(WORDS, 3))


def sender_cmd(bleed, croc, client, relay, code, f):
    if client == "bleed":
        return [bleed, "send", "--relay", relay, "--pass", PASS, "--code", code, str(f)]
    return [croc, "--relay", relay, "--pass", PASS, "--yes", "send", "--code", code,
            "--no-local", str(f)]


def receiver_cmd(bleed, croc, client, relay, code):
    if client == "bleed":
        return [bleed, "receive", "--relay", relay, "--pass", PASS, code]
    return [croc, "--relay", relay, "--pass", PASS, "--yes", code]


def start_relay(bleed, croc, kind, base):
    if kind == "bleed":
        cmd = [bleed, "relay", "--bind", "127.0.0.1", "--port", str(base),
               "--data-ports", f"{base+1},{base+2},{base+3},{base+4}", "--pass", PASS]
    else:
        cmd = [croc, "relay", "--ports", ",".join(str(base + i) for i in range(5))]
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.3)
    return p


def transfer(bleed, croc, client, relay_addr, f, timeout=60):
    code = code3()
    outdir = WORK / ("o_" + code)
    outdir.mkdir(parents=True, exist_ok=True)
    recv = subprocess.Popen(receiver_cmd(bleed, croc, client, relay_addr, code),
                            cwd=str(outdir), stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    time.sleep(0.35)
    t0 = time.perf_counter()
    # capture_output keeps subprocess.run on its selector-based path; with
    # stdout/stderr=DEVNULL and a timeout, CPython polls waitpid with sleeps up
    # to 50 ms and inflates every small transfer by ~30 ms.
    try:
        snd = subprocess.run(sender_cmd(bleed, croc, client, relay_addr, code, f),
                             stdin=subprocess.DEVNULL, capture_output=True,
                             timeout=timeout)
    except subprocess.TimeoutExpired:
        recv.kill()
        shutil.rmtree(outdir, ignore_errors=True)
        return None, False
    try:
        recv.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        recv.kill()
        recv.communicate()
        shutil.rmtree(outdir, ignore_errors=True)
        return None, False
    dt = time.perf_counter() - t0
    got = outdir / f.name
    ok = (snd.returncode == 0 and recv.returncode == 0 and got.exists()
          and got.stat().st_size == f.stat().st_size)
    shutil.rmtree(outdir, ignore_errors=True)
    return dt, ok


def bench_combo(bleed, croc, client, relay_addr, big, small, iters, lat_iters, label):
    big_bytes = big.stat().st_size
    rates = []
    for i in range(iters):
        dt, ok = transfer(bleed, croc, client, relay_addr, big)
        if not ok:
            print(f"[{label}] {client:5s} BIG transfer FAILED (iter {i})", flush=True)
            break
        rates.append(big_bytes / dt / (1024 * 1024))
    lats = []
    for i in range(lat_iters):
        dt, ok = transfer(bleed, croc, client, relay_addr, small)
        if ok:
            lats.append(dt * 1000.0)
    r = f"{sum(rates)/len(rates):6.1f} MB/s" if rates else "FAIL"
    l = f"{sum(lats)/len(lats):6.0f} ms" if lats else "FAIL"
    print(f"[{label}] client={client:5s}  big={r} [{'/'.join(f'{x:.0f}' for x in rates)}]  "
          f"small={l} [{'/'.join(f'{x:.0f}' for x in lats)}]", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bleed", default=str(Path(__file__).resolve().parent.parent / "croc-bleed"))
    ap.add_argument("--croc", default="croc", help="path to official croc v11.7.5")
    ap.add_argument("mode", choices=["local", "tunnel"])
    ap.add_argument("--relay", default="127.0.0.2:9009", help="relay HOST:PORT for tunnel mode")
    ap.add_argument("--base", type=int, default=9809, help="relay base port for local mode")
    ap.add_argument("--big-mb", type=int, default=32)
    ap.add_argument("--iters", type=int, default=3)
    ap.add_argument("--lat-iters", type=int, default=5)
    args = ap.parse_args()

    WORK.mkdir(parents=True, exist_ok=True)
    big = WORK / f"big{args.big_mb}.bin"
    if not big.exists() or big.stat().st_size != args.big_mb * 1024 * 1024:
        big.write_bytes(os.urandom(args.big_mb * 1024 * 1024))
    small = WORK / "small.bin"
    if not small.exists():
        small.write_bytes(os.urandom(4096))

    if args.mode == "tunnel":
        for client in ("bleed", "croc"):
            bench_combo(args.bleed, args.croc, client, args.relay, big, small,
                        args.iters, args.lat_iters, f"tunnel relay={args.relay}")
        return

    for relay_kind in ("bleed", "croc"):
        relay_p = start_relay(args.bleed, args.croc, relay_kind, args.base)
        try:
            for client in ("bleed", "croc"):
                bench_combo(args.bleed, args.croc, client, f"127.0.0.1:{args.base}",
                            big, small, args.iters, args.lat_iters,
                            f"local relay={relay_kind}")
        finally:
            relay_p.terminate()
            time.sleep(0.5)


if __name__ == "__main__":
    main()

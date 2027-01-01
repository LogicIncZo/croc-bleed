#!/usr/bin/env python3
"""End-to-end browser <-> CLI interoperability check for croc-bleed.

Starts a throwaway relay + web server on non-default ports and drives the
official croc-web SPA in headless Chromium (Playwright) against the croc-bleed
CLI in both directions, comparing SHA-256 of the transferred file:

  1. CLI send   -> browser receive (review card -> accept -> download)
  2. browser send -> CLI receive

Notes for automation:
  * The SPA's accept step is a real user action ("Review the incoming files" ->
    Download files button). A human does this naturally; this script clicks it.
  * The SPA uses showDirectoryPicker() when available; in headless Chromium
    that dialog cannot resolve, so the script stubs it out to take the SPA's
    automatic-download fallback (a real browser user just picks a folder).
  * Each case uses a fresh random 3-word code, so a stale room left by a
    crashed earlier run cannot poison the next one.

Prerequisites: built binary (blood build croc_bleed.main -o croc-bleed),
webdist/ present, python3 with playwright + chromium installed.

Usage:
  python3 scripts/e2e_web_cli.py [--bin ./croc-bleed] [--base-port 19509]
                                 [--croc-bin /path/to/official/croc]
"""
import argparse, hashlib, os, random, re, shutil, socket, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORDS = ("amber birch cedar delta ember fable grove harbor ivory jasper kelp "
         "lumen mirth nexus olive prism quartz raven sable tundra umber vapor "
         "willow xenon yarrow zephyr").split()


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def make_code() -> str:
    return "-".join(random.sample(WORDS, 3))


def free_port(base: int) -> bool:
    for off in range(5):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", base + off))
        except OSError:
            return False
        finally:
            s.close()
    return True


def wait_health(url: str, timeout: float = 15.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        try:
            import urllib.request
            with urllib.request.urlopen(url + "/healthz", timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.2)
    return False


def open_receive(pg, url: str, code: str):
    pg.goto(f"{url}/app/", timeout=30000)
    pg.wait_for_timeout(2500)
    pg.get_by_role("button", name=re.compile("receive files", re.I)).first.click()
    pg.wait_for_timeout(500)
    pg.locator("#receive-code").fill(code)
    pg.get_by_role("button", name=re.compile("^receive$", re.I)).first.click()
    pg.wait_for_timeout(1500)


def case_cli_to_web(pg, bin_path: str, relay: str, work: Path, src: Path) -> bool:
    from playwright.sync_api import sync_playwright  # noqa: F401
    code = make_code()
    open_receive(pg, pg._url, code)
    sender = subprocess.Popen(
        [bin_path, "send", "--relay", relay, "--pass", "pass123", "--code", code, str(src)],
        cwd=str(work), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True)
    pg.locator(f"text={src.name}").first.wait_for(timeout=20000)
    with pg.expect_download(timeout=60000) as dl:
        pg.get_by_role("button", name=re.compile("download files", re.I)).first.click()
    got = work / ("web_" + src.name)
    dl.value.save_as(str(got))
    try:
        out, _ = sender.communicate(timeout=30)
    except subprocess.TimeoutExpired:
        sender.kill(); out, _ = sender.communicate()
        print("  sender timed out:", out.strip()[-120:], flush=True)
        return False
    ok = sender.returncode == 0 and got.exists() and sha256(got) == sha256(src)
    if not ok:
        print(f"  sender rc={sender.returncode} out={out.strip()[-120:]}", flush=True)
    return ok


def case_web_to_cli(pg, bin_path: str, relay: str, work: Path, src: Path) -> bool:
    code = make_code()
    pg.goto(pg._url + "/app/", timeout=30000)
    pg.wait_for_timeout(2500)
    pg.get_by_role("button", name=re.compile("^send files$", re.I)).first.click()
    pg.wait_for_timeout(600)
    pg.locator("input[type=file]").first.set_input_files(str(src))
    pg.wait_for_timeout(800)
    pg.get_by_role("button", name=re.compile(r"^send file$", re.I)).first.click()
    link = pg.locator("#direct-browser-link")
    link.wait_for(timeout=20000)
    val = link.input_value() or ""
    m = re.search(r"(?:code=|croc://)([a-z]+-[a-z]+-[a-z]+)", val) or \
        re.search(r"\b([a-z]+-[a-z]+-[a-z]+)\b", val)
    if not m:
        print(f"  no code in link value: {val[:80]!r}", flush=True)
        return False
    code = m.group(1)
    outdir = work / ("out_" + code)
    outdir.mkdir(parents=True, exist_ok=True)
    recv = subprocess.Popen(
        [bin_path, "receive", "--relay", relay, "--pass", "pass123", code],
        cwd=str(outdir), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True)
    try:
        out, _ = recv.communicate(timeout=60)
    except subprocess.TimeoutExpired:
        recv.kill(); out, _ = recv.communicate()
        print("  receiver timed out:", out.strip()[-120:], flush=True)
        return False
    got = outdir / src.name
    ok = recv.returncode == 0 and got.exists() and sha256(got) == sha256(src)
    if not ok:
        print(f"  receiver rc={recv.returncode} out={out.strip()[-120:]}", flush=True)
    return ok


def _recv_cmd(kind, bleed_bin, croc_bin, relay, code):
    if kind == "bleed":
        return [bleed_bin, "receive", "--relay", relay, "--pass", "pass123", code]
    return [croc_bin, "--relay", relay, "--pass", "pass123", "--yes", code]


def _send_cmd(kind, bleed_bin, croc_bin, relay, code, src):
    if kind == "bleed":
        return [bleed_bin, "send", "--relay", relay, "--pass", "pass123", "--code", code, str(src)]
    return [croc_bin, "--relay", relay, "--pass", "pass123", "--yes", "send", "--code", code,
            "--no-local", str(src)]


def case_cli_cli(recv_kind, send_kind, bleed_bin, croc_bin, relay, work, src):
    """CLI -> CLI transfer between bleed and/or official croc binaries."""
    code = make_code()
    outdir = work / ("cli_" + code)
    outdir.mkdir(parents=True, exist_ok=True)
    recv = subprocess.Popen(_recv_cmd(recv_kind, bleed_bin, croc_bin, relay, code),
                            cwd=str(outdir), stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(0.35)
    try:
        snd = subprocess.run(_send_cmd(send_kind, bleed_bin, croc_bin, relay, code, src),
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        recv.kill(); recv.communicate()
        print("  sender timed out", flush=True)
        return False
    try:
        out, _ = recv.communicate(timeout=60)
    except subprocess.TimeoutExpired:
        recv.kill(); out, _ = recv.communicate()
        print("  receiver timed out", flush=True)
        return False
    got = outdir / src.name
    ok = (recv.returncode == 0 and snd.returncode == 0 and got.exists()
          and sha256(got) == sha256(src))
    if not ok:
        print(f"  sender rc={snd.returncode} receiver rc={recv.returncode} "
              f"out={(snd.stdout or '')[-80:]}", flush=True)
    return ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", default=str(ROOT / "croc-bleed"))
    ap.add_argument("--base-port", type=int, default=19509)
    ap.add_argument("--croc-bin", default=None, help="optional official croc binary for extra send cases")
    ap.add_argument("--external-relay", default=None,
                    help="HOST:PORT of an already-running relay (skips starting a local one; "
                         "the relay's banner data ports must be reachable at the same host)")
    ap.add_argument("--relay-ports", default="9009,9010,9011,9012,9013",
                    help="control+data ports the web bridge may dial (with --external-relay)")
    args = ap.parse_args()
    # Transfer subprocesses run with cwd set to temp dirs, so relative binary
    # paths must be resolved before use.
    bin_path = str(Path(args.bin).resolve())
    croc_bin = str(Path(args.croc_bin).resolve()) if args.croc_bin else None

    if not Path(bin_path).exists():
        print(f"binary not found: {args.bin} (build with: blood build croc_bleed.main -o croc-bleed)")
        return 2
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright not installed (pip install playwright && playwright install chromium)")
        return 2

    base = args.base_port
    if not args.external_relay and not free_port(base):
        print(f"ports {base}-{base + 4} busy; pass --base-port")
        return 2
    data_ports = ",".join(str(base + i) for i in range(1, 5))
    web_port = base + 5
    url = f"http://localhost:{web_port}"

    work = Path(tempfile.mkdtemp(prefix="croc-e2e-"))
    if args.external_relay:
        host, _, port_s = args.external_relay.rpartition(":")
        relay_host, relay_port_num = host, int(port_s)
        relay = args.external_relay
        allow_ports = args.relay_ports
        relay_p = None
    else:
        relay_host, relay_port_num = "127.0.0.1", base
        relay = f"127.0.0.1:{base}"
        allow_ports = f"{base},{data_ports}"
        relay_p = subprocess.Popen(
            [bin_path, "relay", "--bind", "127.0.0.1", "--port", str(base),
             "--data-ports", data_ports, "--pass", "pass123"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    web_p = subprocess.Popen(
        [bin_path, "web", "--bind", f"127.0.0.1:{web_port}", "--public", f"localhost:{web_port}",
         "--relay-host", relay_host, "--relay-port", str(relay_port_num),
         "--ports", allow_ports, "--pass", "pass123",
         "--dist", str(ROOT / "webdist")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    results = []
    try:
        if not wait_health(url):
            print("web server did not become healthy")
            return 1
        src = work / "e2e-payload.bin"
        src.write_bytes(os.urandom(200 * 1024))
        small = work / "e2e-small.bin"
        small.write_bytes(os.urandom(4096))

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            ctx = browser.new_context(accept_downloads=True)
            page = ctx.new_page()
            # Headless: skip the native directory picker so the SPA uses its
            # automatic-download fallback (a real browser user just picks a folder).
            page.add_init_script(
                "Object.defineProperty(window, 'showDirectoryPicker', "
                "{ value: undefined, configurable: true });")
            page._url = url  # attach for helpers

            for name, fn, payload in (
                    ("CLI -> browser (200 KiB)", case_cli_to_web, src),
                    ("CLI -> browser (4 KiB, single channel)", case_cli_to_web, small),
                    ("browser -> CLI (200 KiB)", case_web_to_cli, src)):
                try:
                    ok = fn(page, bin_path, relay, work, payload)
                except Exception as e:
                    print(f"FAIL: {name} :: {type(e).__name__}: {str(e)[:120]}", flush=True)
                    ok = False
                print(("PASS: " if ok else "FAIL: ") + name, flush=True)
                results.append(ok)

            if croc_bin and Path(croc_bin).exists():
                # Official GO sender defaults to transport=auto whose local-relay
                # offers are unreachable through the bridge allowlist; force relay.
                try:
                    code = make_code()
                    open_receive(page, url, code)
                    snd = subprocess.Popen(
                        [croc_bin, "--relay", relay, "--pass", "pass123", "--yes",
                         "send", "--code", code, "--transport", "relay", str(src)],
                        cwd=str(work), stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                    page.locator(f"text={src.name}").first.wait_for(timeout=20000)
                    with page.expect_download(timeout=60000) as dl:
                        page.get_by_role("button", name=re.compile("download files", re.I)).first.click()
                    got = work / ("go_web_" + src.name)
                    dl.value.save_as(str(got))
                    try:
                        out, _ = snd.communicate(timeout=30)
                    except subprocess.TimeoutExpired:
                        snd.kill(); out, _ = snd.communicate()
                    ok = snd.returncode == 0 and got.exists() and sha256(got) == sha256(src)
                except Exception as e:
                    print(f"FAIL: official croc -> browser :: {type(e).__name__}: {str(e)[:120]}", flush=True)
                    ok = False
                print(("PASS: " if ok else "FAIL: ") + "official croc -> browser (--transport relay)", flush=True)
                results.append(ok)
            ctx.close(); browser.close()

        cli_cases = [("CLI <- CLI bleed (200 KiB)", "bleed", "bleed")]
        if croc_bin and Path(croc_bin).exists():
            cli_cases += [
                ("CLI bleed -> official croc (200 KiB)", "croc", "bleed"),
                ("CLI official croc -> bleed (200 KiB)", "bleed", "croc"),
            ]
        for name, rk, sk in cli_cases:
            try:
                ok = case_cli_cli(rk, sk, bin_path, croc_bin, relay, work, src)
            except Exception as e:
                print(f"FAIL: {name} :: {type(e).__name__}: {str(e)[:120]}", flush=True)
                ok = False
            print(("PASS: " if ok else "FAIL: ") + name, flush=True)
            results.append(ok)
    finally:
        for p in (web_p, relay_p):
            if p is not None:
                p.terminate()
        shutil.rmtree(work, ignore_errors=True)
    print("SUMMARY:", "ALL PASS" if all(results) else "FAILURES", flush=True)
    return 0 if results and all(results) else 1


if __name__ == "__main__":
    sys.exit(main())

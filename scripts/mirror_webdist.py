#!/usr/bin/env python3
"""Mirror the official croc-web v11.7.5 built web client into webdist/.

Sources:
  1. The Linux-amd64 croc-web release binary (embedded Vite dist + SSR blog pages).
  2. The upstream web/public/ tree at tag v11.7.5 (assets and blog images).

Usage:
  scripts/mirror_webdist.py [--out DIR] [--work-dir DIR] [--port N]

The script downloads the release tarball, runs the binary on a local bind,
crawls the same paths the binary serves (including the lazy chunk closure),
and writes a self-contained static tree. It does not save config.js: the
Blood server generates that file dynamically.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request

TAG = "v11.7.5"
VERSION = TAG.lstrip("v")
SITE = "https://send.cashlessconsumer.in"
TARBALL_URL = (
    f"https://github.com/schollz/croc/releases/download/{TAG}/"
    f"croc-web_{VERSION}_Linux-amd64.tar.gz"
)
TREE_URL = f"https://api.github.com/repos/schollz/croc/git/trees/{TAG}?recursive=1"
RAW_BASE = f"https://raw.githubusercontent.com/schollz/croc/{TAG}/"
BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
ROOT_ENDPOINTS = [
    "/croc-download-sw.js",
    "/croc-ssh-worker.js",
    "/wasm_exec.js",
    "/croc-ssh.wasm",
    "/default.txt",
]
ASSET_RE = re.compile(r"assets/[A-Za-z0-9_.@-]+\.(?:js|css|woff2?|png|jpe?g|webp|svg|ico|wasm)")
RELATIVE_RE = re.compile(r"\./([A-Za-z0-9_.@-]+\.(?:js|css))")
SLUG_LOC_RE = re.compile(r"<loc>https://getcroc\.com/blog/([a-z0-9][a-z0-9-]*)</loc>")
SLUG_HREF_RE = re.compile(r'href="(?:https://getcroc\.com)?/blog/([a-z0-9][a-z0-9-]*)"')


def http_get(url: str, headers: dict[str, str] | None = None, retries: int = 4) -> bytes:
    req_headers = {"User-Agent": BROWSER_UA}
    if headers:
        req_headers.update(headers)
    last: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last = exc
            time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"failed to fetch {url}: {last}")


def fetch_many(jobs: list[tuple[str, str]], workers: int = 8) -> list[str]:
    errors: list[str] = []

    def run(job: tuple[str, str]) -> None:
        url, dest = job
        data = http_get(url)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as handle:
            handle.write(data)

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(run, job): job for job in jobs}
        for future in concurrent.futures.as_completed(futures):
            try:
                future.result()
            except Exception as exc:  # noqa: BLE001
                errors.append(str(exc))
    return errors


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def ensure_binary(work_dir: str) -> str:
    os.makedirs(work_dir, exist_ok=True)
    binary = os.path.join(work_dir, "croc-web")
    if os.path.isfile(binary) and os.access(binary, os.X_OK):
        return binary
    tar_path = os.path.join(work_dir, "croc-web.tar.gz")
    print(f"downloading {TARBALL_URL}")
    data = http_get(TARBALL_URL)
    with open(tar_path, "wb") as handle:
        handle.write(data)
    with tarfile.open(tar_path, "r:gz") as archive:
        archive.extractall(work_dir)
    if not os.path.isfile(binary):
        raise RuntimeError("croc-web binary missing from tarball")
    os.chmod(binary, 0o755)
    return binary


def start_server(binary: str, port: int, log_path: str) -> subprocess.Popen[bytes]:
    log = open(log_path, "wb")
    proc = subprocess.Popen(
        [binary, "--bind", f"127.0.0.1:{port}", "--relays", "1.getcroc.com"],
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        if proc.poll() is not None:
            raise RuntimeError(f"croc-web exited early; see {log_path}")
        try:
            with urllib.request.urlopen(base + "/robots.txt", timeout=2) as resp:
                if resp.status == 200:
                    return proc
        except Exception:  # noqa: BLE001
            time.sleep(0.25)
    proc.terminate()
    raise RuntimeError(f"croc-web did not become ready; see {log_path}")


def write_file(out: str, rel: str, data: bytes) -> None:
    dest = os.path.join(out, rel.lstrip("/"))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "wb") as handle:
        handle.write(data)


def mirror_public(out: str, work_dir: str) -> list[str]:
    tree_path = os.path.join(work_dir, "tree.json")
    data = http_get(TREE_URL)
    with open(tree_path, "wb") as handle:
        handle.write(data)
    tree = json.loads(data)
    if tree.get("truncated"):
        raise RuntimeError("GitHub tree response was truncated")
    jobs: list[tuple[str, str]] = []
    for entry in tree["tree"]:
        path = entry["path"]
        if entry["type"] != "blob" or not path.startswith("web/public/"):
            continue
        rel = path[len("web/public/"):]
        if rel == "config.js":
            continue
        jobs.append((RAW_BASE + urllib.parse.quote(path), os.path.join(out, rel)))
    errors = fetch_many(jobs)
    if errors:
        raise RuntimeError("public/ download errors: " + "; ".join(errors[:5]))
    return [os.path.relpath(dest, out) for _, dest in jobs]


def crawl_site(out: str, base: str) -> None:
    # Root HTML for browser clients.
    index_html = http_get(base + "/", {"Accept": "text/html"})
    # The official SPA goes under app/; the root is the branded croc-bleed landing
    # page written by scripts/build_site.py.
    write_file(out, "app/index.html", index_html)

    # Root endpoints served by the binary itself.
    for path in ROOT_ENDPOINTS:
        write_file(out, path.lstrip("/"), http_get(base + path))

    # Asset closure: seed from index.html, then parse JS/CSS for chunks/fonts.
    fetched: set[str] = set()
    queue: list[str] = []

    def enqueue(path: str) -> None:
        if not path.startswith("/"):
            path = "/" + path
        if path not in fetched:
            fetched.add(path)
            queue.append(path)

    for match in ASSET_RE.findall(index_html.decode("utf-8", "replace")):
        enqueue(match if match.startswith("/") else "/" + match)

    while queue:
        path = queue.pop(0)
        data = http_get(base + path)
        write_file(out, path.lstrip("/"), data)
        text = data.decode("utf-8", "replace")
        for match in ASSET_RE.findall(text):
            enqueue(match if match.startswith("/") else "/" + match)
        directory = os.path.dirname(path)
        for name in RELATIVE_RE.findall(text):
            enqueue(f"{directory}/{name}")

    # Sitemap and robots only: croc-bleed's blog is authored in blog/posts/ and
    # generated by scripts/build_blog.py, so upstream croc blog pages are NOT mirrored.
    # Write our own robots.txt: upstream's points its Sitemap at getcroc.com.
    sitemap = http_get(base + "/sitemap.xml")
    write_file(out, "sitemap.xml", sitemap)
    robots = (
        "User-agent: *\n"
        "Allow: /\n"
        "\n"
        f"Sitemap: {SITE}/sitemap.xml\n"
    )
    write_file(out, "robots.txt", robots.encode("utf-8"))
    print(f"crawled {len(fetched)} assets (run scripts/build_blog.py to generate the croc-bleed blog)")


def verify(out: str) -> int:
    problems: list[str] = []
    assets_dir = os.path.join(out, "assets")
    have_assets = set(os.listdir(assets_dir)) if os.path.isdir(assets_dir) else set()
    for rel in ("app/index.html", "default.txt", "wasm_exec.js", "croc-ssh.wasm",
                "croc-download-sw.js", "croc-ssh-worker.js", "sitemap.xml",
                "robots.txt"):
        if not os.path.isfile(os.path.join(out, rel)):
            problems.append(f"missing {rel}")
    with open(os.path.join(out, "app", "index.html"), "rb") as handle:
        index_html = handle.read()
    if b"<!doctype html>" not in index_html.lower():
        problems.append("index.html is not HTML")
    for ref in set(re.findall(r"/assets/([A-Za-z0-9_.@-]+)", index_html.decode("utf-8", "replace"))):
        if ref not in have_assets:
            problems.append(f"index.html references missing assets/{ref}")
    # Any /assets/ reference in fetched JS/CSS/text must exist.
    for root, _, files in os.walk(out):
        for name in files:
            if not name.endswith((".js", ".css", ".html", ".xml", ".txt")):
                continue
            path = os.path.join(root, name)
            with open(path, "rb") as handle:
                text = handle.read().decode("utf-8", "replace")
            for ref in set(ASSET_RE.findall(text)):
                base_name = os.path.basename(ref)
                if base_name not in have_assets:
                    problems.append(f"{os.path.relpath(path, out)} references missing {ref}")
    with open(os.path.join(out, "croc-ssh.wasm"), "rb") as handle:
        if handle.read(4) != b"\x00asm":
            problems.append("croc-ssh.wasm has bad magic")
    with open(os.path.join(out, "croc.png"), "rb") as handle:
        if handle.read(8) != b"\x89PNG\r\n\x1a\n":
            problems.append("croc.png has bad magic")
    for root, _, files in os.walk(out):
        for name in files:
            path = os.path.join(root, name)
            if os.path.getsize(path) == 0:
                problems.append(f"empty file {os.path.relpath(path, out)}")
    if problems:
        for problem in sorted(set(problems)):
            print("VERIFY FAIL:", problem, file=sys.stderr)
        return 1
    return 0


def count_tree(out: str) -> tuple[int, int]:
    files = 0
    total = 0
    for root, _, names in os.walk(out):
        for name in names:
            files += 1
            total += os.path.getsize(os.path.join(root, name))
    return files, total


def write_readme(out: str) -> None:
    content = f"""# webdist

Static web client mirrored from the official `croc-web` {VERSION} Linux-amd64
release binary and the upstream `web/public/` tree at tag `{TAG}`:

- Release: {TARBALL_URL}
- Upstream public tree: https://github.com/schollz/croc/tree/{TAG}/web/public
- Regenerate: `python3 scripts/mirror_webdist.py`

Contents: the built Vite client (`index.html`, `assets/`), service worker,
SSH worker/WASM and `wasm_exec.js`, the curl installer (`default.txt`), the
SSR blog pages under `blog/<slug>/index.html`, `blog/index.html`,
`blog/feed.xml`, `sitemap.xml` and `robots.txt`.

`config.js` is intentionally not mirrored: the server generates it dynamically
(`window.__CROC_RUNTIME_CONFIG__`).

Notes:
- `sitemap.xml` comes from the running v11.7.5 binary (it lists all published
  blog slugs); the `web/public/sitemap.xml` file at the tag is stale and has
  fewer entries. All other `web/public/` files are mirrored as-is.
- Blog pages are stored as directory indexes (`blog/<slug>/index.html`), which
  matches the layout embedded in the official binary.
- Requires network access to GitHub during regeneration; the reference binary
  is cached under the work directory (`/tmp/opencode/croc-web-ref` by default).
"""
    with open(os.path.join(out, "README.md"), "w", encoding="utf-8") as handle:
        handle.write(content)


def main() -> int:
    default_out = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "webdist"
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=default_out, help="output directory")
    parser.add_argument(
        "--work-dir",
        default="/tmp/opencode/croc-web-ref",
        help="download/build directory for the release binary",
    )
    parser.add_argument("--port", type=int, default=0, help="local port (0 = pick free)")
    parser.add_argument(
        "--no-clean", action="store_true", help="keep existing files in --out"
    )
    args = parser.parse_args()

    out = os.path.abspath(args.out)
    if not args.no_clean and os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out, exist_ok=True)
    os.makedirs(args.work_dir, exist_ok=True)

    binary = ensure_binary(args.work_dir)
    port = args.port or free_port()
    log_path = os.path.join(args.work_dir, "server.log")
    print(f"starting croc-web on 127.0.0.1:{port}")
    proc = start_server(binary, port, log_path)
    try:
        base = f"http://127.0.0.1:{port}"
        public_files = mirror_public(out, args.work_dir)
        print(f"mirrored {len(public_files)} web/public files")
        crawl_site(out, base)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

    write_readme(out)
    rc = verify(out)
    files, total = count_tree(out)
    print(f"webdist: {files} files, {total} bytes ({total / (1024 * 1024):.2f} MiB)")
    return rc


if __name__ == "__main__":
    sys.exit(main())

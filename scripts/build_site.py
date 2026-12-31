#!/usr/bin/env python3
"""Assemble the branded croc-bleed landing page at webdist/index.html.

The official croc web client SPA lives at webdist/app/index.html (mirrored from
the release binary by scripts/mirror_webdist.py). This script:
  * copies site/index.html to webdist/index.html (branded landing page),
  * rebrands the /app/ SPA's title/meta tags and favicon,
  * writes the plain-text response for curl/wget clients (webdist/default.txt),
  * ensures /app/ exists.

Run after scripts/mirror_webdist.py and scripts/build_blog.py.
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "webdist"
SITE = "https://send.cashlessconsumer.in"

DEFAULT_TXT = """croc-bleed — clean-room croc in pure Blood
============================================

Send and receive files end-to-end encrypted in the browser:
  https://send.cashlessconsumer.in/

Source and native Blood CLI/relay/web server:
  https://github.com/LogicIncZo/croc-bleed

Blog:
  https://send.cashlessconsumer.in/blog/

The original croc project (whose protocol this implements) lives at
https://getcroc.com/ and https://github.com/schollz/croc
"""


BRAND_CSS = """
<style id="croc-bleed-brand-css">
/* croc-bleed brand layer over the official croc web client */
:root, :root[data-theme="light"], :root[data-theme="dark"] {
  --canvas: #0b0e11 !important;
  --background: #0f141b !important;
  --foreground: #f5f0e6 !important;
  --muted: #9aa3b2 !important;
  --subtle: #79828f !important;
  --soft-border: rgba(245, 240, 230, 0.22) !important;
  --panel-tint: #121821 !important;
  --danger: #ff7a8a !important;
  --sas-words: #ffd75f !important;
  background: #0b0e11 !important;
  color-scheme: dark !important;
}
html, body { background: #0b0e11 !important; color: #f5f0e6 !important; }
.donation-banner { display: none !important; }
.brand-illustration { border-radius: 14px; border: 1px solid rgba(215, 38, 61, 0.6) !important; background: #0b0e11 !important; padding: 6px; width: clamp(96px, 12vw, 150px) !important; }
.site-header { padding-bottom: 20px !important; }
.site-shell { padding-top: 18px !important; }
.task-switcher button[aria-pressed="true"], .primary-button { background: #d7263d !important; border-color: #d7263d !important; color: #fff !important; }
.primary-button:hover:not(:disabled), .task-switcher button[aria-pressed="true"]:hover:not(:disabled) { background: #ea354d !important; border-color: #ea354d !important; color: #fff !important; }
.drop-zone:hover:not(:disabled), .drop-zone[data-dragging="true"] { background: #d7263d !important; border-color: #d7263d !important; color: #fff !important; }
.footer-theme-toggle { display: none !important; }
a { text-decoration-color: rgba(215, 38, 61, 0.6); }
#cb-brandbar { background: rgba(11, 14, 17, 0.94); border-bottom: 1px solid rgba(245, 240, 230, 0.14); font-family: "DejaVu Sans Mono", ui-monospace, monospace; position: relative; z-index: 20; }
#cb-brandbar .cb-in { max-width: 1080px; margin: 0 auto; padding: 12px 16px; display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
#cb-brandbar a.cb-logo { display: flex; align-items: center; gap: 9px; text-decoration: none; color: #f5f0e6; font-weight: 700; font-size: 1.05rem; letter-spacing: -0.02em; }
#cb-brandbar a.cb-logo img { width: 32px; height: 32px; border-radius: 8px; }
#cb-brandbar .cb-bleed { color: #d7263d; }
#cb-brandbar .cb-tag { color: #8a94a6; font-size: 0.72rem; letter-spacing: 0.08em; text-transform: uppercase; margin-left: 4px; }
#cb-brandbar .cb-pqc { color: #f0b3bd; border: 1px solid rgba(215, 38, 61, 0.45); border-radius: 999px; padding: 2px 8px; font-size: 0.66rem; letter-spacing: 0.04em; white-space: nowrap; }
#cb-brandbar nav { margin-left: auto; display: flex; gap: 16px; font-size: 0.78rem; }
#cb-brandbar nav a { color: #8a94a6; text-decoration: none; }
#cb-brandbar nav a:hover { color: #f5f0e6; }
@media (max-width: 720px) { #cb-brandbar .cb-tag { display: none; } #cb-brandbar nav { gap: 12px; } }
</style>
"""

BRAND_BAR = """<div id="cb-brandbar">
      <div class="cb-in">
        <a class="cb-logo" href="/"><img src="/brand/mark.svg" alt=""><span>croc<span class="cb-bleed">-bleed</span></span></a>
        <span class="cb-tag">clean-room croc in pure Blood</span>
        <span class="cb-pqc" title="Post-quantum key exchange is not supported yet">SPAKE2 · no PQC yet</span>
        <nav><a href="/">Home</a><a href="/blog/">Blog</a><a href="https://logiczoinc.github.io/croc-bleed/" target="_blank" rel="noopener">Docs</a><a href="https://github.com/LogicIncZo/croc-bleed" target="_blank" rel="noopener">GitHub</a><a href="https://getcroc.com/" target="_blank" rel="noopener">Original croc</a></nav>
      </div>
    </div>"""

BRAND_JS = """<script id="croc-bleed-brand-js">
(function () {
  var okBlog = ["/blog/", "/blog/hello-croc-bleed/", "/blog/how-croc-bleed-speaks-croc/", "/blog/hosting-croc-bleed/"];
  function swap() {
    var imgs = document.querySelectorAll("img.brand-illustration");
    for (var i = 0; i < imgs.length; i++) {
      if (imgs[i].getAttribute("src") !== "/brand/mark.svg") {
        imgs[i].setAttribute("src", "/brand/mark.svg");
        imgs[i].setAttribute("alt", "croc-bleed");
      }
    }
    var title = document.querySelector(".site-title");
    if (title && title.textContent && title.textContent.indexOf("croc-bleed") === -1 && title.textContent.indexOf("croc:") === 0) {
      title.textContent = title.textContent.replace(/^croc:/, "croc-bleed:");
    }
    var links = document.querySelectorAll('a[href^="/blog/"]');
    for (var j = 0; j < links.length; j++) {
      var p = links[j].getAttribute("href");
      if (okBlog.indexOf(p) === -1) links[j].setAttribute("href", "/blog/");
    }
    var teaser = document.querySelector(".home-blog-teaser");
    if (teaser && !teaser.getAttribute("data-cb-patched")) {
      var h = teaser.querySelector(".home-blog-heading h2");
      if (h) h.textContent = "croc-bleed blog";
      var s = teaser.querySelector(".home-blog-heading span");
      if (s) s.textContent = "Read all posts";
      var items = [
        ["/blog/hello-croc-bleed/", "Introducing croc-bleed", "2 min read"],
        ["/blog/how-croc-bleed-speaks-croc/", "How croc-bleed speaks croc", "3 min read"],
        ["/blog/hosting-croc-bleed/", "Hosting croc-bleed: a lean stack", "2 min read"]
      ];
      var anchors = teaser.querySelectorAll(".home-blog-list > a");
      for (var k = 0; k < anchors.length && k < items.length; k++) {
        anchors[k].setAttribute("href", items[k][0]);
        var st = anchors[k].querySelector("strong");
        if (st) st.textContent = items[k][1];
        var sm = anchors[k].querySelector("small");
        if (sm) sm.textContent = items[k][2];
      }
      teaser.setAttribute("data-cb-patched", "1");
    }
  }
  function start() {
    swap();
    if (window.MutationObserver && document.body) {
      new MutationObserver(swap).observe(document.body, { childList: true, subtree: true });
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
</script>"""


def patch_app_index(path: Path) -> None:
    html = path.read_text(encoding="utf-8")
    orig = html
    if "</head>" in html:
        head, rest = html.split("</head>", 1)
    else:
        head, rest = html, ""
    head = re.sub(r"<title>[^<]*</title>", "<title>croc-bleed — send and receive files</title>", head, count=1)
    head = head.replace('<meta name="application-name" content="croc web" />',
                        '<meta name="application-name" content="croc-bleed" />')
    head = head.replace('href="https://getcroc.com/"', f'href="{SITE}/app/"')
    head = head.replace('content="https://getcroc.com/"', f'content="{SITE}/app/"')
    head = head.replace('https://getcroc.com/croc.png', f'{SITE}/brand/og.png')
    head = head.replace('content="croc"', 'content="croc-bleed"')
    if '<link rel="icon" href="/brand/favicon.svg"' not in head:
        head += '    <link rel="icon" href="/brand/favicon.svg" type="image/svg+xml">\n  '
    if 'id="croc-bleed-brand-css"' in head:
        head = re.sub(r'\n*<style id="croc-bleed-brand-css">.*?</style>\n*', '\n', head, flags=re.S)
    head = head.rstrip() + "\n" + BRAND_CSS
    html = head + "</head>" + rest
    if 'id="cb-brandbar"' in html:
        html = re.sub(r'<div id="cb-brandbar">.*?\n    </div>', lambda _: BRAND_BAR, html, count=1, flags=re.S)
    else:
        html = html.replace("<body>", "<body>\n    " + BRAND_BAR, 1)
    if 'id="croc-bleed-brand-js"' in html:
        html = re.sub(r'<script id="croc-bleed-brand-js">.*?</script>', lambda _: BRAND_JS, html, flags=re.S)
    else:
        html = html.replace("</body>", "  " + BRAND_JS + "\n  </body>", 1)
    if html != orig:
        path.write_text(html, encoding="utf-8")


def main() -> int:
    src = ROOT / "site" / "index.html"
    if not src.is_file():
        raise SystemExit(f"missing {src}")
    if not (DIST / "app" / "index.html").is_file():
        raise SystemExit("missing webdist/app/index.html (run scripts/mirror_webdist.py first)")
    shutil.copyfile(src, DIST / "index.html")
    patch_app_index(DIST / "app" / "index.html")
    (DIST / "default.txt").write_text(DEFAULT_TXT, encoding="utf-8")
    print("wrote webdist/index.html (brand landing), rebranded webdist/app/index.html, wrote default.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())

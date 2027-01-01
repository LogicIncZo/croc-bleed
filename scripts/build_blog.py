#!/usr/bin/env python3
"""Build the croc-bleed blog from blog/posts/*.md into webdist/blog/.

Replaces any upstream croc blog pages in webdist/blog. Links to the original croc
project (https://getcroc.com/, its blog and source) appear only as explicit
upstream-credit links in post footers and the blog index lede. Also rewrites
webdist/blog/feed.xml and webdist/sitemap.xml for the croc-bleed site.
"""
from __future__ import annotations

import html
import re
import shutil
import sys
from datetime import date, datetime, timezone
from email.utils import format_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POSTS_DIR = ROOT / "blog" / "posts"
OUT_DIR = ROOT / "webdist" / "blog"
SITE = "https://send.cashlessconsumer.in"
REPO = "https://github.com/LogicIncZo/croc-bleed"
RELEASES = REPO + "/releases/latest"
CASHESSCONSUMER = "https://www.cashlessconsumer.in/"
GITHUB_CC = "https://github.com/CashlessConsumer"
YOUTUBE = "https://www.youtube.com/@cashlessconsumer"
X_URL = "https://x.com/CashlessCnsmr"
ORIGINAL = "https://getcroc.com/"
ORIGINAL_BLOG = "https://getcroc.com/blog/"

CSS = """
:root {
  --ink: #0b0e11; --panel: #121821; --panel-2: #0e1319;
  --bone: #f5f0e6; --crimson: #d7263d; --green: #1f9e8e; --slate: #8a94a6;
  --line: rgba(245, 240, 230, 0.14);
  --mono: "DejaVu Sans Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  --sans: Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
}
* { box-sizing: border-box; }
html { background: var(--ink); }
body {
  margin: 0; color: var(--bone); background:
    radial-gradient(1200px 600px at 80% -10%, rgba(215, 38, 61, 0.10), transparent 60%),
    radial-gradient(900px 500px at -10% 110%, rgba(31, 158, 142, 0.08), transparent 60%),
    var(--ink);
  font-family: var(--sans); line-height: 1.65; -webkit-font-smoothing: antialiased;
}
a { color: var(--bone); text-decoration-color: rgba(215, 38, 61, 0.6); text-underline-offset: 3px; }
a:hover { color: #fff; text-decoration-color: var(--crimson); }
.wrap { max-width: 820px; margin: 0 auto; padding: 0 24px; }
header.site { border-bottom: 1px solid var(--line); background: rgba(11, 14, 17, 0.88); position: sticky; top: 0; backdrop-filter: blur(10px); z-index: 5; }
header.site .bar { display: flex; align-items: center; gap: 14px; padding: 14px 24px; max-width: 1000px; margin: 0 auto; }
.brand { display: flex; align-items: center; gap: 10px; text-decoration: none; font-family: var(--mono); font-weight: 700; font-size: 1.1rem; letter-spacing: -0.02em; }
.brand img { width: 34px; height: 34px; border-radius: 8px; }
.brand .bleed { color: var(--crimson); }
nav.top { margin-left: auto; display: flex; flex-wrap: wrap; gap: 18px; font-family: var(--mono); font-size: 0.82rem; }
nav.top a { text-decoration: none; color: var(--slate); }
nav.top a:hover, nav.top a.active { color: var(--bone); }
.kicker { font-family: var(--mono); text-transform: uppercase; letter-spacing: 0.14em; font-size: 0.72rem; color: var(--crimson); }
.hero { padding: 60px 0 26px; }
.hero h1 { font-size: clamp(2rem, 5.2vw, 3.1rem); line-height: 1.08; letter-spacing: -0.03em; margin: 12px 0 14px; }
.hero p.lede { color: var(--slate); font-size: 1.1rem; max-width: 64ch; margin: 0; }
.post-list { list-style: none; padding: 0; margin: 28px 0 60px; display: grid; gap: 18px; }
.post-card { display: block; padding: 22px 24px; border: 1px solid var(--line); border-radius: 14px; background: linear-gradient(180deg, rgba(18, 24, 33, 0.85), rgba(14, 19, 25, 0.7)); text-decoration: none; transition: border-color .15s ease; }
.post-card:hover { border-color: rgba(215, 38, 61, 0.55); }
.post-card h2 { margin: 8px 0 8px; font-size: 1.35rem; letter-spacing: -0.015em; }
.post-card p { margin: 0; color: var(--slate); }
.post-meta { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; font-family: var(--mono); font-size: 0.76rem; color: var(--slate); }
.post-meta .tag { color: var(--green); }
article.post { padding: 46px 0 30px; }
article.post h1 { font-size: clamp(2rem, 5vw, 2.8rem); line-height: 1.1; letter-spacing: -0.03em; margin: 12px 0 14px; }
article.post .lede { color: var(--slate); font-size: 1.1rem; margin: 0 0 30px; }
article.post h2 { font-size: 1.45rem; margin: 38px 0 12px; letter-spacing: -0.015em; }
article.post h3 { font-size: 1.12rem; margin: 26px 0 8px; }
article.post p { margin: 0 0 16px; }
article.post ul, article.post ol { margin: 0 0 18px; padding-left: 24px; }
article.post li { margin: 6px 0; }
article.post li::marker { color: var(--crimson); }
article.post blockquote { margin: 20px 0; padding: 12px 18px; border-left: 3px solid var(--green); background: rgba(31, 158, 142, 0.08); color: var(--bone); border-radius: 0 10px 10px 0; }
article.post blockquote p { margin: 0; }
article.post code { font-family: var(--mono); font-size: 0.88em; background: var(--panel-2); border: 1px solid var(--line); border-radius: 5px; padding: 1px 5px; }
article.post pre { margin: 18px 0 22px; padding: 16px 18px; overflow-x: auto; background: var(--panel-2); border: 1px solid var(--line); border-radius: 12px; line-height: 1.5; }
article.post pre code { background: none; border: 0; padding: 0; font-size: 0.83rem; }
article.post strong { color: #fff; }
article.post hr { border: 0; border-top: 1px solid var(--line); margin: 32px 0; }
.post-footer { margin: 34px 0 70px; padding: 20px 22px; border: 1px solid var(--line); border-radius: 14px; background: var(--panel-2); color: var(--slate); font-size: 0.95rem; }
.post-footer a { color: var(--bone); }
footer.site { border-top: 1px solid var(--line); padding: 28px 0 40px; color: var(--slate); font-family: var(--mono); font-size: 0.78rem; }
footer.site .row { display: flex; flex-wrap: wrap; gap: 10px 22px; justify-content: space-between; }
footer.site a { color: var(--slate); }
.back { font-family: var(--mono); font-size: 0.8rem; margin: 26px 0 0; }
@media (max-width: 640px) { .hero { padding-top: 36px; } nav.top { gap: 12px; } header.site .bar { flex-wrap: wrap; } }
"""


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def inline(text: str) -> str:
    codes: list[str] = []

    def stash(m: re.Match[str]) -> str:
        codes.append(esc(m.group(1)))
        return f"\x00{len(codes) - 1}\x00"

    text = re.sub(r"`([^`]+)`", stash, text)
    text = esc(text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*([^*]+)\*(?![\w*])", r"<em>\1</em>", text)
    for i, c in enumerate(codes):
        text = text.replace(f"\x00{i}\x00", f"<code>{c}</code>")
    return text


def markdown(text: str) -> str:
    lines = text.splitlines()
    out: list[str] = []
    para: list[str] = []
    list_kind: str | None = None
    in_code = False
    code_lines: list[str] = []
    code_lang = ""

    def flush_para() -> None:
        nonlocal para
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para = []

    def close_list() -> None:
        nonlocal list_kind
        if list_kind:
            out.append(f"</{list_kind}>")
            list_kind = None

    for line in lines:
        if in_code:
            if line.strip().startswith("```"):
                cls = f' class="language-{esc(code_lang)}"' if code_lang else ""
                out.append(f"<pre><code{cls}>{esc(chr(10).join(code_lines))}</code></pre>")
                in_code = False
                code_lines = []
                code_lang = ""
            else:
                code_lines.append(line)
            continue
        if line.strip().startswith("```"):
            flush_para()
            close_list()
            in_code = True
            code_lang = line.strip()[3:].strip()
            continue
        s = line.strip()
        if not s:
            flush_para()
            close_list()
            continue
        if s in ("---", "***"):
            flush_para()
            close_list()
            out.append("<hr>")
            continue
        m = re.match(r"^(#{2,4})\s+(.*)$", s)
        if m:
            flush_para()
            close_list()
            level = len(m.group(1))
            out.append(f"<h{level}>{inline(m.group(2))}</h{level}>")
            continue
        m = re.match(r"^>\s?(.*)$", s)
        if m:
            flush_para()
            close_list()
            out.append(f"<blockquote><p>{inline(m.group(1))}</p></blockquote>")
            continue
        m = re.match(r"^[-*]\s+(.*)$", s)
        if m:
            flush_para()
            if list_kind != "ul":
                close_list()
                out.append("<ul>")
                list_kind = "ul"
            out.append(f"<li>{inline(m.group(1))}</li>")
            continue
        m = re.match(r"^\d+[.)]\s+(.*)$", s)
        if m:
            flush_para()
            if list_kind != "ol":
                close_list()
                out.append("<ol>")
                list_kind = "ol"
            out.append(f"<li>{inline(m.group(1))}</li>")
            continue
        if list_kind:
            out.append(f"<li>{inline(s)}</li>")
            continue
        para.append(s)
    flush_para()
    close_list()
    return "\n".join(out)


def parse_post(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
    if not m:
        raise SystemExit(f"missing front matter: {path}")
    meta: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if not line.strip():
            continue
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip()
    body = m.group(2).strip()
    for key in ("title", "slug", "date", "summary"):
        if key not in meta:
            raise SystemExit(f"{path}: missing {key}")
    words = len(re.findall(r"\w+", body))
    return {
        **meta,
        "body_html": markdown(body),
        "reading": max(1, round(words / 200)),
    }


def page(title: str, description: str, body: str, *, active: str = "blog", canonical: str = "") -> str:
    nav = [
        ("/app/", "Transfer", active == "app"),
        ("/blog/", "Blog", active == "blog"),
        ("https://logicinczo.github.io/croc-bleed/", "Docs", False),
        (REPO, "GitHub", False),
    ]
    nav_html = "".join(
        f'<a href="{href}"{" class=\"active\"" if act else ""}{" target=\"_blank\" rel=\"noopener\"" if href.startswith("http") else ""}>{label}</a>'
        for href, label, act in nav
    )
    can = f'\n  <link rel="canonical" href="{esc(canonical)}">' if canonical else ""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(description)}">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(description)}">
  <meta property="og:type" content="website">
  <meta property="og:url" content="{esc(canonical or SITE + '/blog/')}">
  <meta property="og:image" content="{SITE}/brand/og.png">
  <meta name="theme-color" content="#0b0e11">
  <link rel="icon" href="/brand/favicon.svg" type="image/svg+xml">
  <link rel="alternate" type="application/rss+xml" title="croc-bleed blog" href="/blog/feed.xml">{can}
  <style>{CSS}</style>
</head>
<body>
  <header class="site">
    <div class="bar">
      <a class="brand" href="/"><img src="/brand/mark.svg" alt=""><span>croc<span class="bleed">-bleed</span></span></a>
      <nav class="top">{nav_html}</nav>
    </div>
  </header>
  <main class="wrap">
{body}
  </main>
  <footer class="site">
    <div class="wrap row">
      <span>croc-bleed · clean-room croc in pure Blood · <a href="{SITE}/">send.cashlessconsumer.in</a></span>
      <span><a href="https://logicinczo.github.io/croc-bleed/">docs</a> · <a href="{RELEASES}">releases</a> · <a href="{REPO}">source</a> · <a href="{CASHESSCONSUMER}">CashlessConsumer</a> · <a href="{GITHUB_CC}">GitHub</a> · <a href="{YOUTUBE}">YouTube</a> · <a href="{X_URL}">X</a> · <a href="/blog/feed.xml">rss</a></span>
    </div>
  </footer>
</body>
</html>
"""


def main() -> int:
    posts = [parse_post(p) for p in sorted(POSTS_DIR.glob("*.md"))]
    posts.sort(key=lambda p: p["date"], reverse=True)
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True)

    cards = []
    for p in posts:
        cards.append(
            f'<li><a class="post-card" href="/blog/{esc(p["slug"])}/">'
            f'<div class="post-meta"><span>{esc(p["date"])}</span><span>·</span><span>{p["reading"]} min read</span>'
            f'{(" <span>·</span><span class=\"tag\">" + esc(p["tag"]) + "</span>") if p.get("tag") else ""}</div>'
            f'<h2>{esc(p["title"])}</h2><p>{esc(p["summary"])}</p></a></li>'
        )
    index_body = f"""    <section class="hero">
      <div class="kicker">croc-bleed blog</div>
      <h1>Field notes from a clean-room croc in pure Blood.</h1>
      <p class="lede">Notes on the protocol, the Blood implementation, and running a croc-compatible relay and web client for <a href="{SITE}/">send.cashlessconsumer.in</a>. For the upstream project, see <a href="{ORIGINAL}">getcroc.com</a> and its <a href="{ORIGINAL_BLOG}">blog</a>.</p>
    </section>
    <ul class="post-list">
{chr(10).join(cards)}
    </ul>"""
    (OUT_DIR / "index.html").write_text(
        page("croc-bleed blog — clean-room croc in pure Blood", "Field notes from croc-bleed, a clean-room implementation of the croc file-transfer protocol in Blood.", index_body, active="blog", canonical=SITE + "/blog/"),
        encoding="utf-8",
    )

    for p in posts:
        url = f"{SITE}/blog/{p['slug']}/"
        footer = f"""      <div class="post-footer">
        <p style="margin:0 0 8px">croc-bleed is a clean-room implementation of the croc v11 wire protocol written in <a href="https://github.com/anomalyco/blood">Blood</a>. The original croc — the software behind <a href="{ORIGINAL}">getcroc.com</a> — is by Zack Scholl; its <a href="{ORIGINAL_BLOG}">blog</a> and <a href="https://github.com/schollz/croc">source</a> are the reference for the protocol.</p>
        <p class="back" style="margin:0"><a href="/blog/">← All posts</a> · <a href="/">Open croc-bleed</a> · <a href="{REPO}">Source on GitHub</a></p>
      </div>"""
        body = f"""    <article class="post">
      <div class="post-meta"><span>{esc(p["date"])}</span><span>·</span><span>{p["reading"]} min read</span>{(" <span>·</span><span class=\"tag\">" + esc(p["tag"]) + "</span>") if p.get("tag") else ""}</div>
      <h1>{esc(p["title"])}</h1>
      <p class="lede">{esc(p["summary"])}</p>
      {p["body_html"]}
      {footer}
    </article>"""
        d = OUT_DIR / p["slug"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(page(f'{p["title"]} — croc-bleed blog', p["summary"], body, active="blog", canonical=url), encoding="utf-8")

    def rfc822(s: str) -> str:
        d = datetime.combine(date.fromisoformat(s), datetime.min.time(), tzinfo=timezone.utc)
        return format_datetime(d)

    items = "\n".join(
        f"""    <item>
      <title>{esc(p["title"])}</title>
      <link>{SITE}/blog/{esc(p["slug"])}/</link>
      <guid isPermaLink="true">{SITE}/blog/{esc(p["slug"])}/</guid>
      <pubDate>{rfc822(p["date"])}</pubDate>
      <description>{esc(p["summary"])}</description>
    </item>"""
        for p in posts
    )
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>croc-bleed blog</title>
    <link>{SITE}/blog/</link>
    <description>Field notes from a clean-room croc in pure Blood.</description>
    <language>en</language>
{items}
  </channel>
</rss>
"""
    (OUT_DIR / "feed.xml").write_text(feed, encoding="utf-8")

    sitemap = ["<?xml version=\"1.0\" encoding=\"UTF-8\"?>", "<urlset xmlns=\"http://www.sitemaps.org/schemas/sitemap/0.9\">",
               f"  <url><loc>{SITE}/</loc></url>", f"  <url><loc>{SITE}/app/</loc></url>", f"  <url><loc>{SITE}/blog/</loc></url>"]
    for p in posts:
        sitemap.append(f"  <url><loc>{SITE}/blog/{p['slug']}/</loc><lastmod>{p['date']}</lastmod></url>")
    sitemap.append("</urlset>\n")
    (ROOT / "webdist" / "sitemap.xml").write_text("\n".join(sitemap), encoding="utf-8")

    print(f"built {len(posts)} posts into {OUT_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

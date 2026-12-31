# webdist

Static web client mirrored from the official `croc-web` 11.7.5 Linux-amd64
release binary and the upstream `web/public/` tree at tag `v11.7.5`:

- Release: https://github.com/schollz/croc/releases/download/v11.7.5/croc-web_11.7.5_Linux-amd64.tar.gz
- Upstream public tree: https://github.com/schollz/croc/tree/v11.7.5/web/public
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

#!/usr/bin/env python3
"""Assemble the branded croc-bleed landing page and `/app/` shell in webdist/.

The official croc web client SPA lives at webdist/app/index.html (mirrored from
the release binary by scripts/mirror_webdist.py). The Blood program
`croc_bleed.sitebuild.main` (src/sitebuild.blood, using blood-web's
`web.build.Site`) performs the site generation:
  * renders site/index.html to webdist/index.html (branded landing page),
  * rebrands the /app/ SPA's title/meta tags, brand bar + source-version chip,
    brand CSS/JS, JSON-LD and favicon,
  * rewrites the SPA entry bundle literals and content-hashes its filename,
  * writes the plain-text response for curl/wget clients (webdist/default.txt).

Run after scripts/mirror_webdist.py and scripts/build_blog.py.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    proc = subprocess.run(
        ["blood", "run", "croc_bleed.sitebuild.main", "--", str(ROOT)],
        cwd=str(ROOT),
    )
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())

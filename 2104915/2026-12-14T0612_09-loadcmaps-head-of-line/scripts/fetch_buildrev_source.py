#!/usr/bin/env python3
"""Fetch exact build-revision source files (symbol-server revision) for call-site verification."""
from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

OUTDIR = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/buildrev-source")
REV = "e1faf9f52600559fe0ac1366c4f05c58cf746cd7"
BASE = f"https://raw.githubusercontent.com/mozilla-firefox/firefox/{REV}"
FILES = [
    "gfx/thebes/gfxTextRun.cpp",
    "gfx/thebes/SharedFontList.cpp",
    "gfx/thebes/gfxPlatformFontList.h",
    "gfx/thebes/gfxPlatformFontList.cpp",
]
PROXY = urllib.request.ProxyHandler({"http": "http://127.0.0.1:7897", "https": "http://127.0.0.1:7897"})
OPENER = urllib.request.build_opener(PROXY)


def fetch(url: str) -> bytes:
    last = None
    for attempt in range(5):
        try:
            return OPENER.open(urllib.request.Request(url), timeout=120).read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2)
    raise RuntimeError(f"fetch failed {url}: {last}")


def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for rel in FILES:
        url = f"{BASE}/{rel}"
        data = fetch(url)
        dest = OUTDIR / Path(rel).name
        dest.write_bytes(data)
        manifest[rel] = {"url": url, "bytes": len(data), "path": str(dest)}
        print("fetched", rel, len(data), "bytes ->", dest)
    (OUTDIR / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
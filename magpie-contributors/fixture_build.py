"""Download a frozen fixture of the live Contributors page (default + ?all=1) and assets.

Stdlib only. Writes files under fixture/ and SHA256SUMS.json. Never uploads anything.
"""
import hashlib
import json
import os
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "fixture")
BASE = "https://usemagpie.ai"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:162.0) Gecko/20100101 Firefox/162.0"

ITEMS = {
    "default.html": "/docs/contributors",
    "all1.html": "/docs/contributors?all=1",
    "docs.css": "/docs.css",
    "wall.js": "/wall.js",
    "contributors-replay.js": "/contributors-replay.js",
    "docs.js": "/docs.js",
    "omarchy.js": "/omarchy.js",
    "wall.json": "/contributors/wall.json",
    "replay.json": "/contributors/replay.json",
    "array.js": "/r/static/array.js",
    "magpie-small.svg": "/img/magpie-small.svg",
}


def fetch(url, timeout=90):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        enc = resp.headers.get("Content-Encoding", "")
        if enc == "gzip":
            import gzip

            raw = gzip.decompress(raw)
        return resp.status, raw, resp.headers.get("Content-Type", "")


def main():
    os.makedirs(OUT, exist_ok=True)
    manifest = {"fetched_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "base": BASE, "items": {}}
    for name, path in ITEMS.items():
        url = BASE + path
        try:
            status, raw, ctype = fetch(url)
        except Exception as exc:  # noqa: BLE001
            manifest["items"][name] = {"url": url, "error": str(exc)}
            print(f"FAIL {name} {url} {exc}")
            continue
        dst = os.path.join(OUT, name)
        with open(dst, "wb") as fh:
            fh.write(raw)
        manifest["items"][name] = {
            "url": url,
            "status": status,
            "content_type": ctype,
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        print(f"{name:24s} {status} {len(raw):>9d} {hashlib.sha256(raw).hexdigest()[:16]}")
    with open(os.path.join(OUT, "SHA256SUMS.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1)
    print("wrote", os.path.join(OUT, "SHA256SUMS.json"))


if __name__ == "__main__":
    main()

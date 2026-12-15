"""Assemble a historical Magpie Contributors fixture from a source checkout.

The complete page = the committed docs/contributors.html shell with the
rendered wall fragment (site/credits-cli.mjs `wall` -> contributors/en.html)
injected into the shell's #wall element (the site worker does exactly this via
HTMLRewriter().on("#wall")).

This is PARAMETERIZED so any historical checkout (e.g. the actual Dec-12 HEAD
6f4848f0c5) can be reconstructed reproducibly — no hardcoded developer paths.
The reconstruction inputs are explicit CLI args / env, and the manifest records
them so the provenance is self-describing.

Writes (relative to --out):
  fixture/default.html            full page (shell + wall)
  fixture/wall.js                 historical finder (pre-virtualization)
  fixture/contributors-replay.js  historical replay (per-person canvases)
  fixture/docs.css / docs.js      historical styles + scrollspy
  fixture/contributors-music.js   replay music
  fixture/omarchy.js              optional Linux-only script
  fixture/bird.js                 logo animation
  fixture/magpie-small.svg        logo
  fixture/favicon.png, img/*.png  shell-referenced images
  fixture/contributors/replay.json  replay data (fetched by replay.js)
  fixture/contributors.json       contributor data (provenance)
  fixture/contributors/{en,zh,ja}.html  wall fragments (for reference)
  fixture-manifest.json           provenance + SHA-256

Runs stdlib-only. Never modifies the source worktree.

Usage:
  python assemble_fixture.py \
    --src <magpie-checkout> --scratch <dir-with-generated-wall> \
    --out <fixture-output-dir> --source-commit <sha> \
    [--source-label <label>] [--method <method>] [--api-note <note>]
"""
import argparse
import hashlib
import json
import os
import re
import shutil


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", required=True, help="path to the magpie checkout (historical commit)")
    ap.add_argument("--scratch", required=True,
                    help="dir containing the generated wall: contributors/{en,zh,ja}.html, "
                         "contributors/replay.json, contributors.json")
    ap.add_argument("--out", required=True, help="output directory (fixture/ + fixture-manifest.json written here)")
    ap.add_argument("--source-commit", required=True, help="the git commit the fixture is built from")
    ap.add_argument("--source-label", default="", help="human-readable label for the source commit")
    ap.add_argument("--method", default="", help="reconstruction method description")
    ap.add_argument("--api-note", default="", help="API-derived-fields note")
    ap.add_argument("--repo", default="yetone/magpie", help="source repo (default yetone/magpie)")
    a = ap.parse_args()

    fix = os.path.join(a.out, "fixture")
    os.makedirs(fix, exist_ok=True)
    os.makedirs(os.path.join(fix, "contributors"), exist_ok=True)
    os.makedirs(os.path.join(fix, "img"), exist_ok=True)

    shell = os.path.join(a.src, "site", "public", "docs", "contributors.html")
    wall_fragment = os.path.join(a.scratch, "contributors", "en.html")

    manifest = {
        "source_repo": a.repo,
        "source_commit": a.source_commit,
        "source_commit_label": a.source_label or "",
        "method": a.method or f"checkout {a.source_commit} + node site/credits-cli.mjs wall",
        "api_derived_fields": a.api_note or "",
        "items": {},
    }

    # 1. Assemble default.html = shell with wall fragment injected into #wall.
    with open(shell, encoding="utf-8") as fh:
        sh = fh.read()
    with open(wall_fragment, encoding="utf-8") as fh:
        wall = fh.read().rstrip("\n")
    if 'id="wall"' not in sh:
        raise SystemExit(f"shell {shell} has no #wall element")
    m = re.search(r'(<div id="wall"[^>]*>)(.*?)(</div>)', sh, re.S)
    if not m:
        raise SystemExit(f"could not locate #wall div in {shell}")
    page = sh[:m.start(2)] + wall + sh[m.end(2):]
    dst = os.path.join(fix, "default.html")
    with open(dst, "w", encoding="utf-8", newline="") as fh:
        fh.write(page)
    manifest["items"]["default.html"] = {
        "source": "docs/contributors.html shell + credits-cli wall fragment (en.html)",
        "bytes": len(page.encode("utf-8")),
        "sha256": hashlib.sha256(page.encode("utf-8")).hexdigest(),
        "cw_who_rows": page.count("cw-who"),
        "cw_part_tables": page.count("cw-part"),
        "has_data_wall_virtualization": "data-wall=" in page,
    }
    print(f"default.html: {len(page.encode('utf-8'))} bytes, cw-who={page.count('cw-who')}")

    # 2. Copy the generated wall fragments (en/zh/ja) + data for reference.
    for lang in ("en", "zh", "ja"):
        src = os.path.join(a.scratch, "contributors", f"{lang}.html")
        if os.path.isfile(src):
            d = os.path.join(fix, "contributors", f"{lang}.html")
            shutil.copyfile(src, d)
            manifest["items"][f"contributors/{lang}.html"] = {
                "source": f"generated (credits-cli wall) commit {a.source_commit}",
                "bytes": os.path.getsize(d), "sha256": sha256(d)}
    for name, srcsub in (("replay.json", "contributors/replay.json"), ("contributors.json", "contributors.json")):
        src = os.path.join(a.scratch, srcsub)
        if os.path.isfile(src):
            d = os.path.join(fix, name) if name == "contributors.json" else os.path.join(fix, "contributors", name)
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copyfile(src, d)
            manifest["items"][("contributors/" if name != "contributors.json" else "") + name] = {
                "source": f"generated (credits-cli wall) commit {a.source_commit}",
                "bytes": os.path.getsize(d), "sha256": sha256(d)}

    # 3. Copy the historical assets verbatim (relative source -> fixture dest).
    assets = [
        ("site/public/wall.js", "wall.js"),
        ("site/public/contributors-replay.js", "contributors-replay.js"),
        ("site/public/docs.css", "docs.css"),
        ("site/public/docs.js", "docs.js"),
        ("site/public/contributors-music.js", "contributors-music.js"),
        ("site/public/omarchy.js", "omarchy.js"),
        ("site/public/bird.js", "bird.js"),
        ("site/public/img/magpie-small.svg", "magpie-small.svg"),
        ("site/public/favicon.png", "favicon.png"),
        ("site/public/img/icon-256.png", "img/icon-256.png"),
        ("site/public/img/og.png", "img/og.png"),
    ]
    for rel, dest in assets:
        src = os.path.join(a.src, rel.replace("/", os.sep))
        if not os.path.isfile(src):
            print(f"  (missing asset) {rel}")
            continue
        d = os.path.join(fix, dest)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(src, d)
        manifest["items"][dest] = {"source": rel, "bytes": os.path.getsize(d), "sha256": sha256(d)}
        print(f"  {dest}: {os.path.getsize(d)} bytes")

    with open(os.path.join(a.out, "fixture-manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1)
    print(f"wrote {os.path.join(a.out, 'fixture-manifest.json')}")


if __name__ == "__main__":
    main()

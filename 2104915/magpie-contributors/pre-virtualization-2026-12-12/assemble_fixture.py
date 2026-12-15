"""Assemble the historical (pre-virtualization) Magpie Contributors fixture.

Source: yetone/magpie @ 4aa95364d7de49ac22d77f0ee40be149c19db13a (refactor
parent; page-identical to the Dec-12 main HEAD 6f4848f0c5).

The complete page = the committed docs/contributors.html shell with the
rendered wall fragment (site/credits-cli.mjs `wall` -> contributors/en.html)
injected into the shell's #wall element (the worker does exactly this via
HTMLRewriter().on("#wall")).

This writes:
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
"""
import hashlib
import json
import os
import re
import shutil

HIST = r"S:\apps\llm\agentwork\.tmp\magpie-historical"       # worktree @ 4aa95364d7
SCRATCH = r"C:\Users\takomi\AppData\Local\Temp\hist-scratch"  # generated wall/data
OUT = r"S:\apps\llm\agentwork\.tmp\fontipc-2104915-repo\2104915\magpie-contributors\pre-virtualization-2026-12-12"
FIX = os.path.join(OUT, "fixture")
SRC_COMMIT = "4aa95364d7de49ac22d77f0ee40be149c19db13a"

SHELL = os.path.join(HIST, "site", "public", "docs", "contributors.html")
WALL_FRAGMENT = os.path.join(SCRATCH, "contributors", "en.html")
GENERATED = os.path.join(SCRATCH, "contributors.json")

# Assets copied verbatim from the historical source tree (source -> dest).
ASSETS = [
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


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    os.makedirs(FIX, exist_ok=True)
    os.makedirs(os.path.join(FIX, "contributors"), exist_ok=True)
    os.makedirs(os.path.join(FIX, "img"), exist_ok=True)
    manifest = {
        "source_repo": "yetone/magpie",
        "source_commit": SRC_COMMIT,
        "source_commit_label": "refactor parent (page-identical to Dec-12 main HEAD 6f4848f0c5)",
        "generated_at_utc": "2026-12-15T05:28:08Z",  # from contributors.json generated
        "method": "checkout 4aa95364d7 + node site/credits-cli.mjs wall (no GH token, no plugins clone: deterministic git-derived)",
        "api_derived_fields": "excluded (issue authors / X accounts / Discord joins / commit-address logins not reproducible as of Dec 12; no GH token -> authors()/profiles()/commitLogins() return empty)",
        "items": {},
    }

    # 1. Assemble default.html = shell with wall fragment injected into #wall.
    with open(SHELL, encoding="utf-8") as fh:
        shell = fh.read()
    with open(WALL_FRAGMENT, encoding="utf-8") as fh:
        wall = fh.read().rstrip("\n")
    if 'id="wall"' not in shell:
        raise SystemExit("shell has no #wall element")
    # Replace the #wall element's inner content with the wall fragment.
    def repl(m):
        inner = wall
        return m.group(0)[: m.start(1)] + inner + m.group(0)[m.end(1):]
    # find the #wall div and replace everything between its > and </div>
    m = re.search(r'(<div id="wall"[^>]*>)(.*?)(</div>)', shell, re.S)
    if not m:
        raise SystemExit("could not locate #wall div")
    page = shell[:m.start(2)] + wall + shell[m.end(2):]
    dst = os.path.join(FIX, "default.html")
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
        src = os.path.join(SCRATCH, "contributors", f"{lang}.html")
        if os.path.isfile(src):
            d = os.path.join(FIX, "contributors", f"{lang}.html")
            shutil.copyfile(src, d)
            manifest["items"][f"contributors/{lang}.html"] = {
                "source": f"generated (credits-cli wall) commit {SRC_COMMIT}", "bytes": os.path.getsize(d),
                "sha256": sha256(d)}
    for name, srcsub in (("replay.json", "contributors/replay.json"), ("contributors.json", "contributors.json")):
        src = os.path.join(SCRATCH, srcsub)
        if os.path.isfile(src):
            d = os.path.join(FIX, name) if name == "contributors.json" else os.path.join(FIX, "contributors", name)
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copyfile(src, d)
            manifest["items"][("contributors/" if name != "contributors.json" else "") + name] = {
                "source": f"generated (credits-cli wall) commit {SRC_COMMIT}", "bytes": os.path.getsize(d),
                "sha256": sha256(d)}

    # 3. Copy the historical assets verbatim.
    for rel, dest in ASSETS:
        src = os.path.join(HIST, rel.replace("/", os.sep))
        if not os.path.isfile(src):
            print(f"  (missing asset) {rel}")
            continue
        d = os.path.join(FIX, dest)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(src, d)
        manifest["items"][dest] = {"source": rel, "bytes": os.path.getsize(d), "sha256": sha256(d)}
        print(f"  {dest}: {os.path.getsize(d)} bytes")

    with open(os.path.join(OUT, "fixture-manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1)
    print("wrote fixture-manifest.json")


if __name__ == "__main__":
    main()

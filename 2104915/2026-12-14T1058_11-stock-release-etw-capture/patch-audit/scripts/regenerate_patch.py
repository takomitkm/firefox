#!/usr/bin/env python3
"""Regenerate the unified patch from orig/mod trees and verify it applies/reproduces."""
import hashlib
import shutil
import subprocess
from pathlib import Path

BASE = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic")
PT = BASE / "patch-tree"
PATCH = BASE / "patch" / "fontinit-diagnostic.patch"
FILES = [
    "dom/ipc/ContentParent.cpp",
    "gfx/thebes/SharedFontList.cpp",
    "gfx/thebes/gfxDWriteFontList.cpp",
    "gfx/thebes/gfxPlatformFontList.cpp",
    "ipc/glue/MessageChannel.cpp",
    "ipc/glue/MessageChannel.h",
]
NEW = "gfx/thebes/FontInitDiagnostics.h"


def diff_pair(rel: str) -> str:
    a = PT / "orig" / rel
    b = PT / "mod" / rel
    r = subprocess.run(["diff", "-u", "--label", f"a/{rel}", "--label", f"b/{rel}", str(a), str(b)],
                       capture_output=True, text=True)
    return r.stdout


def main() -> None:
    chunks = [diff_pair(rel) for rel in FILES]
    # new file
    r = subprocess.run(["diff", "-uN", "--label", f"a/{NEW}", "--label", f"b/{NEW}", "/dev/null", str(PT / "mod" / NEW)],
                       capture_output=True, text=True)
    chunks.insert(0, r.stdout)
    text = "".join(chunks)
    PATCH.write_text(text, encoding="utf-8")
    print("patch bytes", PATCH.stat().st_size, "sha256", hashlib.sha256(PATCH.read_bytes()).hexdigest())
    print("hunks", sum(1 for ln in text.splitlines() if ln.startswith("@@")))

    # verify apply
    WORK = PT / "apply-test2"
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    shutil.copytree(PT / "orig", WORK / "a")
    p = WORK / "t.patch"
    p.write_text(text, encoding="utf-8")
    # rewrite labels a/ b/ already; patch -p1 in WORK/a expects a/<rel> paths relative to WORK
    r = subprocess.run(["patch", "-p1", "-i", str(p)], cwd=WORK / "a", capture_output=True, text=True)
    print("apply exit", r.returncode)
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr)
        return
    ok = True
    for rel in FILES + [NEW]:
        a = WORK / "a" / rel
        b = PT / "mod" / rel
        same = a.exists() and b.exists() and a.read_bytes() == b.read_bytes()
        print(("MATCH " if same else "DIFF  ") + rel)
        ok = ok and same
    print("REPRODUCES MOD TREE" if ok else "MISMATCH")


if __name__ == "__main__":
    main()

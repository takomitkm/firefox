#!/usr/bin/env python3
"""Regenerate the v3 diagnostic patch from patch-tree/orig -> patch-tree/v3
and verify it applies cleanly and reproduces the v3 tree byte-for-byte.

v3 fixes over v2 (reconciliation session 2026-12-14):
  7.1 FontInitDiagnostics.h MarkerTaskEvent used undeclared aStartIndex -> aIndex
      + corrected channelHash width comment (64-bit xor fold, not 32-bit)
      + removed stale diagIpcId() reference.
  7.2 duplicate publish-end: outer gfxPlatformFontList marker renamed
      init-publish (AddFaces keeps publish-begin/end ownership).
  7.3 create-face-end now emitted on CreateFontFace failure (v1=0, v2=HRESULT).
  7.4 ipc task-post / ipc task-run now carry chan=(seqno, LossyNarrowChannelId)
      compound identity; comment documents lock-scope legality and collision
      bound.
"""
import hashlib
import shutil
import subprocess
from pathlib import Path

BASE = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic")
PT = BASE / "patch-tree"
PATCH = BASE / "patch" / "fontinit-diagnostic.v3.patch"
FILES = [
    "gfx/thebes/moz.build",
    "gfx/thebes/gfxPlatformFontList.cpp",
    "gfx/thebes/gfxDWriteFontList.cpp",
    "gfx/thebes/SharedFontList.cpp",
    "dom/ipc/ContentParent.cpp",
    "ipc/glue/MessageChannel.cpp",
    "ipc/glue/MessageChannel.h",
]
NEW = "gfx/thebes/FontInitDiagnostics.h"
TREE = "v3"


def diff_pair(rel: str) -> str:
    a = PT / "orig" / rel
    b = PT / TREE / rel
    r = subprocess.run(["diff", "-u", "--label", f"a/{rel}", "--label", f"b/{rel}", str(a), str(b)],
                       capture_output=True, text=True)
    return r.stdout


def main() -> None:
    chunks = [diff_pair(rel) for rel in FILES if (PT / TREE / rel).exists()]
    r = subprocess.run(["diff", "-uN", "--label", f"a/{NEW}", "--label", f"b/{NEW}", "/dev/null", str(PT / TREE / NEW)],
                       capture_output=True, text=True)
    chunks.insert(0, r.stdout)
    text = "".join(chunks)
    PATCH.write_text(text, encoding="utf-8", newline="\n")
    digest = hashlib.sha256(PATCH.read_bytes()).hexdigest()
    print("patch bytes", PATCH.stat().st_size, "sha256", digest)
    print("hunks", sum(1 for ln in text.splitlines() if ln.startswith("@@")))

    WORK = PT / f"apply-test-{TREE}"
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    shutil.copytree(PT / "orig", WORK / "a")
    p = WORK / "t.patch"
    p.write_text(text, encoding="utf-8")
    r = subprocess.run(["patch", "-p1", "-i", str(p)], cwd=WORK / "a", capture_output=True, text=True)
    print("apply exit", r.returncode)
    if r.returncode != 0:
        print(r.stdout[-3000:])
        print(r.stderr[-3000:])
        return
    ok = True
    for rel in FILES + [NEW]:
        a = WORK / "a" / rel
        b = PT / TREE / rel
        if not b.exists():
            continue
        same = a.exists() and a.read_bytes() == b.read_bytes()
        print(("MATCH " if same else "DIFF  ") + rel)
        ok = ok and same
    print("REPRODUCES V3 TREE" if ok else "MISMATCH")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Verify the patch applies cleanly to exact-REV originals and reproduces mod tree.

Uses GNU patch in a throwaway copy; does not modify orig/ or mod/.
"""
import filecmp
import shutil
import subprocess
from pathlib import Path

BASE = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic")
PT = BASE / "patch-tree"
PATCH = BASE / "patch" / "fontinit-diagnostic.patch"
WORK = BASE / "patch-tree" / "apply-test"


def main() -> None:
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    shutil.copytree(PT / "orig", WORK / "a")
    # Rewrite headers to a/<path> b/<path> so -p1 applies to the copied tree.
    text = PATCH.read_text(encoding="utf-8")
    lines = []
    for line in text.splitlines(keepends=True):
        if line.startswith("--- orig/"):
            lines.append("--- a/" + line[len("--- orig/"):])
        elif line.startswith("+++ mod/"):
            lines.append("+++ b/" + line[len("+++ mod/"):])
        else:
            lines.append(line)
    p = WORK / "test.patch"
    p.write_text("".join(lines), encoding="utf-8")
    r = subprocess.run(["patch", "-p1", "--dry-run", "-i", str(p)], cwd=WORK / "a", capture_output=True, text=True)
    print("=== dry-run stdout ===")
    print(r.stdout)
    print("=== dry-run stderr ===")
    print(r.stderr)
    print("exit:", r.returncode)
    if r.returncode != 0:
        return
    r = subprocess.run(["patch", "-p1", "-i", str(p)], cwd=WORK / "a", capture_output=True, text=True)
    print("=== apply exit ===", r.returncode)
    print(r.stdout)
    # Compare applied files against mod tree
    ok = True
    for rel in [
        "dom/ipc/ContentParent.cpp",
        "gfx/thebes/SharedFontList.cpp",
        "gfx/thebes/gfxDWriteFontList.cpp",
        "gfx/thebes/gfxPlatformFontList.cpp",
        "ipc/glue/MessageChannel.cpp",
        "ipc/glue/MessageChannel.h",
        "gfx/thebes/FontInitDiagnostics.h",
    ]:
        a = WORK / "a" / rel
        b = PT / "mod" / rel
        same = a.exists() and b.exists() and filecmp.cmp(a, b, shallow=False)
        print(f"{'MATCH' if same else 'DIFF '} {rel}")
        ok = ok and same
    print("PATCH REPRODUCES MOD TREE" if ok else "MISMATCH")


if __name__ == "__main__":
    main()
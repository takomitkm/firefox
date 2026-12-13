#!/usr/bin/env python3
"""Inline the new-file diff into the patch (replacing the 'Only in' line)."""
from pathlib import Path

BASE = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic")
PATCH = BASE / "patch" / "fontinit-diagnostic.patch"
NEWFILE = BASE / "patch-tree" / "newfile.diff"


def main() -> None:
    t = PATCH.read_text(encoding="utf-8")
    nf = NEWFILE.read_text(encoding="utf-8")
    marker = "Only in mod/gfx/thebes: FontInitDiagnostics.h\n"
    assert marker in t, "marker not found"
    t = t.replace(marker, nf)
    PATCH.write_text(t, encoding="utf-8")
    print("inlined; total lines:", t.count("\n"))
    print("hunks:", sum(1 for line in t.splitlines() if line.startswith("@@")))


if __name__ == "__main__":
    main()

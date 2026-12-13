#!/usr/bin/env python3
"""Lightweight semantic lint: check marker helper names used vs declared, and basic call shape."""
import re
from pathlib import Path

BASE = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic/patch-tree/mod")


def main() -> None:
    header = (BASE / "gfx/thebes/FontInitDiagnostics.h").read_text(encoding="utf-8")
    declared = set(re.findall(r"inline\s+(?:void|uint64_t|uint32_t|bool)\s+(\w+)\s*\(", header))
    declared |= {"NextId"}
    print("declared helpers:", sorted(declared))

    files = [
        "gfx/thebes/gfxPlatformFontList.cpp",
        "gfx/thebes/gfxDWriteFontList.cpp",
        "gfx/thebes/SharedFontList.cpp",
        "dom/ipc/ContentParent.cpp",
    ]
    used = {}
    for rel in files:
        t = (BASE / rel).read_text(encoding="utf-8")
        for name in re.findall(r"fontinitdiag::(\w+)\s*\(", t):
            used[name] = used.get(name, 0) + 1
        # count unbalanced marker calls by counting ';' after Marker occurrences roughly
        for m in re.finditer(r"fontinitdiag::(Marker\w+)\s*\(", t):
            start = m.start()
            depth = 0
            i = m.end() - 1
            ok = False
            while i < len(t):
                if t[i] == "(":
                    depth += 1
                elif t[i] == ")":
                    depth -= 1
                    if depth == 0:
                        j = i + 1
                        while j < len(t) and t[j] in " \t\r\n":
                            j += 1
                        ok = j < len(t) and t[j] == ";"
                        break
                i += 1
            if not ok:
                line = t.count("\n", 0, start) + 1
                print(f"  SUSPECT {rel}:{line} {m.group(1)} (no trailing ;)")
    print("\nused counts:")
    for k, v in sorted(used.items()):
        mark = "" if k in declared else "  <-- NOT DECLARED"
        print(f"  {k}: {v}{mark}")


if __name__ == "__main__":
    main()
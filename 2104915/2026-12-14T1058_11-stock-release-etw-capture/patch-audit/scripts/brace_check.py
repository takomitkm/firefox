#!/usr/bin/env python3
"""Brace/paren balance check on patched files ( crude but catches mangling)."""
from pathlib import Path

FILES = [
    "dom/ipc/ContentParent.cpp",
    "gfx/thebes/FontInitDiagnostics.h",
    "gfx/thebes/SharedFontList.cpp",
    "gfx/thebes/gfxDWriteFontList.cpp",
    "gfx/thebes/gfxPlatformFontList.cpp",
    "ipc/glue/MessageChannel.cpp",
    "ipc/glue/MessageChannel.h",
]
BASE = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic/patch-tree")


def strip_code(text: str) -> str:
    """Remove comments and string/char literals (approximate)."""
    out = []
    i = 0
    n = len(text)
    state = None
    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if state is None:
            if c == "/" and nxt == "/":
                state = "line"
                i += 2
                continue
            if c == "/" and nxt == "*":
                state = "block"
                i += 2
                continue
            if c == '"':
                state = "str"
                i += 1
                continue
            if c == "'":
                state = "chr"
                i += 1
                continue
            out.append(c)
            i += 1
        elif state == "line":
            if c == "\n":
                state = None
                out.append(c)
            i += 1
        elif state == "block":
            if c == "*" and nxt == "/":
                state = None
                i += 2
                continue
            i += 1
        elif state == "str":
            if c == "\\":
                i += 2
                continue
            if c == '"':
                state = None
            i += 1
        elif state == "chr":
            if c == "\\":
                i += 2
                continue
            if c == "'":
                state = None
            i += 1
    return "".join(out)


def main() -> None:
    ok = True
    for rel in FILES:
        for side in ("orig", "mod"):
            p = BASE / side / rel
            if not p.exists():
                continue
            code = strip_code(p.read_text(encoding="utf-8", errors="replace"))
            braces = code.count("{") - code.count("}")
            parens = code.count("(") - code.count(")")
            brackets = code.count("[") - code.count("]")
            flag = "" if (braces == 0 and parens == 0 and brackets == 0) else "  <-- IMBALANCE"
            if flag:
                ok = False
            print(f"{side:4s} {rel:45s} braces={braces:+d} parens={parens:+d} brackets={brackets:+d}{flag}")
    print("ALL BALANCED" if ok else "IMBALANCE DETECTED")


if __name__ == "__main__":
    main()

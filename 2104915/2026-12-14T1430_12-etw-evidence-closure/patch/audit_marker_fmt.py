#!/usr/bin/env python3
"""Static audit of v2 diagnostic patch marker calls (fmt specs vs args)."""
import re
from pathlib import Path

V2 = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic/patch-tree/v2")
FILES = ["gfx/thebes/FontInitDiagnostics.h", "gfx/thebes/gfxPlatformFontList.cpp",
         "gfx/thebes/gfxDWriteFontList.cpp", "gfx/thebes/SharedFontList.cpp",
         "dom/ipc/ContentParent.cpp", "ipc/glue/MessageChannel.cpp",
         "ipc/glue/MessageChannel.h"]
SPEC_RE = re.compile(r"%(?:-?\d+)?(?:ll|l|h|hh)?[diuoxXeEfgGsc]")


def marker_calls(text: str):
    """Yield (fmt_string, arg_blob, line_no) for FontInit marker macro calls."""
    for mm in re.finditer(r'"((?:[^"\\]|\\.)*)"', text):
        s = mm.group(1)
        if not SPEC_RE.search(s) or "ev=" not in s and "ipc " not in s and "recv " not in s:
            continue
        start = mm.end()
        depth = 1
        i = start
        while depth > 0 and i < len(text):
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                depth -= 1
            i += 1
        yield s, text[start:i - 1], text[:mm.start()].count("\n") + 1


def main() -> None:
    issues = []
    for f in FILES:
        text = (V2 / f).read_text(encoding="utf-8")
        for s, args, ln in marker_calls(text):
            # top-level comma split of the arg blob
            depth = 0
            parts = []
            cur = []
            in_str = False
            j = 0
            while j < len(args):
                c = args[j]
                if in_str:
                    if c == "\\":
                        cur.append(args[j:j + 2])
                        j += 2
                        continue
                    if c == '"':
                        in_str = False
                elif c == '"':
                    in_str = True
                elif c == "(":
                    depth += 1
                elif c == ")":
                    depth -= 1
                elif c == "," and depth == 0:
                    parts.append("".join(cur).strip())
                    cur = []
                    j += 1
                    continue
                cur.append(c)
                j += 1
            if "".join(cur).strip():
                parts.append("".join(cur).strip())
            specs = SPEC_RE.findall(s)
            if len(specs) != len(parts):
                issues.append((f, ln, s[:70], len(specs), len(parts), parts))
    print("fmt/arg mismatches:", len(issues))
    for f, ln, s, ns, na, parts in issues:
        print(f"\n  {f}:{ln}\n    fmt: {s}\n    specs={ns} args={na}\n    args={parts}")


if __name__ == "__main__":
    main()

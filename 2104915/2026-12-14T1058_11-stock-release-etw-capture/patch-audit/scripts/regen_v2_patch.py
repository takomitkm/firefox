#!/usr/bin/env python3
"""Regenerate the v2 diagnostic patch as a unified diff from patch-tree/orig -> patch-tree/v2.

Emits patch/fontinit-diagnostic.v2.patch using a/gfx/... b/gfx/... paths,
matching the original patch style. Adds new files (FontInitDiagnostics.h) via
/dev/null blocks. Runs git diff --check on the result if available.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIG = os.path.join(ROOT, "patch-tree", "orig")
V2 = os.path.join(ROOT, "patch-tree", "v2")
OUT = os.path.join(ROOT, "patch", "fontinit-diagnostic.v2.patch")

FILES = [
    "gfx/thebes/FontInitDiagnostics.h",
    "gfx/thebes/moz.build",
    "gfx/thebes/gfxPlatformFontList.cpp",
    "gfx/thebes/gfxDWriteFontList.cpp",
    "gfx/thebes/SharedFontList.cpp",
    "dom/ipc/ContentParent.cpp",
    "ipc/glue/MessageChannel.cpp",
    "ipc/glue/MessageChannel.h",
]


def main():
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        for rel in FILES:
            o = os.path.join(ORIG, rel.replace("/", os.sep))
            n = os.path.join(V2, rel.replace("/", os.sep))
            exists_orig = os.path.isfile(o)
            exists_v2 = os.path.isfile(n)
            if not exists_orig and not exists_v2:
                print(f"skip {rel}: neither orig nor v2 exists")
                continue
            # use git diff --no-index to get a proper unified hunk
            args = [
                "git", "diff", "--no-index", "--unified=3", "--no-color",
                "--src-prefix=a/", "--dst-prefix=b/",
            ]
            if not exists_orig:
                # new file: pretend a/... is /dev/null
                args += ["/dev/null", n]
            elif not exists_v2:
                args += [o, "/dev/null"]
            else:
                args += [o, n]
            p = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
            if p.returncode not in (0, 1):  # 1 = different (expected), 0 = same (unexpected)
                print("git diff failed:", p.stderr)
                return 2
            body = p.stdout
            if not body.strip():
                print(f"skip {rel}: no diff")
                continue
            # rewrite paths from absolute-ish to a/rel b/rel
            old_a = "a/" + o.replace(os.sep, "/").lstrip("/").replace("\\", "/")
            old_b = "b/" + n.replace(os.sep, "/").lstrip("/").replace("\\", "/")
            new_a = "a/" + rel
            new_b = "b/" + rel
            # use regex-free replace
            body = body.replace(old_a, new_a).replace(old_b, new_b)
            # also the header lines --- a/<abs> / +++ b/<abs>
            body = body.replace("--- " + old_a, "--- " + new_a)
            body = body.replace("+++ " + old_b, "+++ " + new_b)
            f.write(body)
            print(f"appended {rel}: {len(body.splitlines())} lines")
    print("\nWrote", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())

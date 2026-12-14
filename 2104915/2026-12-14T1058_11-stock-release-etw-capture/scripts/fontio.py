#!/usr/bin/env python3
"""Find font-related file opens (via OpenPath) for my instance during window."""
import csv
from collections import Counter


def isfont(p):
    pl = (p or "").lower()
    exts = (".ttf", ".ttc", ".otf", ".woff", ".woff2")
    return ("fonts/" in pl.replace("\\", "/") or pl.endswith(exts)
            or "fontcache" in pl or "dwrite" in pl)


def main() -> None:
    kr = list(csv.DictReader(open("kernel_events.csv", encoding="utf-8-sig")))
    font = [r for r in kr if isfont(r.get("OpenPath"))]
    print("font-related OpenPath events (whole capture):", len(font))
    paths = Counter(r["OpenPath"] for r in font)
    for p, c in paths.most_common(40):
        print(f"  {c:4d} {p}")
    print("by pid:", Counter(r["ProcessId"] for r in font).most_common())
    print("by pid/thread:", Counter((r["ProcessId"], r["ThreadId"]) for r in font).most_common(10))
    # how many OpenPath values are present at all among all kernel rows
    withop = [r for r in kr if r.get("OpenPath")]
    print(f"\nkernel rows with OpenPath populated: {len(withop)} of {len(kr)}")
    # windows font dir hits specifically
    wf = [r for r in withop if "fonts" in r["OpenPath"].replace("\\", "/").lower()]
    print("rows with 'fonts' in OpenPath:", len(wf))
    for r in wf[:20]:
        print("  ", r["SystemTime"], r["ProcessId"], r["ThreadId"], r["Name"], r["OpenPath"])


if __name__ == "__main__":
    main()
#!/usr/bin/env python3
"""Correlate kernel file I/O / page faults / context switches with the
InitializeFamily transaction window for my instance PIDs.

Kernel FileIo 'Create'/'Read' events include a FileName field; filter for font
extensions and the Windows Fonts path. Also count HardFaults and CSwitch for the
parent (GeckoMain) thread during the window.
"""
import csv
import datetime as dt
from collections import Counter, defaultdict

PARENT = "25436"
CONTENT = "11248"
FONT_MARKERS = (".ttf", ".ttc", ".otf", ".woff", "windows\\fonts", "fontcache",
                "dwrite", "gdi32", "user32")


def pt(x):
    return dt.datetime.fromisoformat(x)


def load(name):
    return list(csv.DictReader(open(name, encoding="utf-8-sig")))


def main() -> None:
    ff = load("firefox_events.csv")
    ipf = [r for r in ff if r.get("MarkerName") == "PContent::Msg_InitializeFamily"]
    starts = sorted((r for r in ipf if r["Phase"] == "2"), key=lambda r: r["SystemTime"])
    ends = sorted((r for r in ipf if r["Phase"] == "3"), key=lambda r: r["SystemTime"])
    win = [(pt(a["SystemTime"]), pt(b["SystemTime"]), i)
           for i, (a, b) in enumerate(zip(starts, ends), 1)]
    t0 = min(s for s, _, _ in win)
    t1 = max(e for _, e, _ in win)
    print(f"transaction window content-clock: {t0} .. {t1} ({(t1-t0).total_seconds()*1000:.2f} ms)")
    for s, e, i in win:
        print(f"  tx{i}: {s} .. {e} = {(e-s).total_seconds()*1000:.3f} ms (child {CONTENT} thread {next((r['ThreadId'] for r in ipf if r['Phase']=='2' and pt(r['SystemTime'])==s),'?')})")

    kr = load("kernel_events.csv")
    print(f"\nkernel rows: {len(kr)}  by name: {Counter(r['Name'] for r in kr).most_common()}")
    print(f"kernel by pid: {Counter(r['ProcessId'] for r in kr).most_common()}")

    # Font file creates/reads in the window, any pid, flagging parent/child.
    font_events = []
    for r in kr:
        if r["Name"] not in ("FileIo",) and "File" not in r["Name"]:
            continue
        blob = " ".join(str(v) for v in r.values()).lower()
        if any(m in blob for m in FONT_MARKERS):
            font_events.append(r)
    print(f"\nfont-related file events (whole capture): {len(font_events)}")
    for r in font_events[:30]:
        st = pt(r["SystemTime"])
        inwin = any(s <= st <= e for s, e, _ in win)
        extra = {k: v for k, v in r.items() if k not in ("SystemTime", "ProcessId", "ThreadId", "Name") and v}
        print(f"  [{'IN' if inwin else '  '} {r['ProcessId']:>6}/{r['ThreadId']:>6}] {r['Name']:9s} {r['SystemTime']}  {str(extra)[:150]}")

    # Parent thread state during windows: CSwitch / HardFault counts.
    print("\nparent thread activity inside transaction windows:")
    for s, e, i in win:
        cs = [r for r in kr if r["Name"] in ("CSwitch", "ReadyThread") and r["ProcessId"] == PARENT and s <= pt(r["SystemTime"]) <= e]
        hf = [r for r in kr if "Fault" in r["Name"] and r["ProcessId"] in (PARENT, CONTENT) and s <= pt(r["SystemTime"]) <= e]
        print(f"  tx{i} ({(e-s).total_seconds()*1000:.3f} ms): parentCSwitch={len(cs)} faults(P+C)={len(hf)}")

    # What is the parent doing overall (Firefox marker tasks) near/around window.
    print("\nparent(25436) Firefox marker tasks during transaction window (top):")
    near = Counter()
    for r in ff:
        if r["ProcessId"] != PARENT:
            continue
        st = pt(r["SystemTime"])
        if t0 <= st <= t1:
            near[r["Task"] or r["MarkerName"] or "(flow/blank)"] += 1
    for k, v in near.most_common(20):
        print(f"  {v:6d} {k[:80]}")


if __name__ == "__main__":
    main()
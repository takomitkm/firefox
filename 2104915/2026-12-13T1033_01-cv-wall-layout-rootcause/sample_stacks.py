"""Dump sample stacks in a time window from a Firefox profile.

Usage: python sample_stacks.py <profile.json> <proc_idx> <thread_idx> <w0_ms> <w1_ms>
"""
import json, sys
from collections import Counter

def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def main(path, pi, ti, w0, w1):
    prof = load(path)
    t = prof["processes"][pi]["threads"][ti]
    strings = t["stringTable"]
    ft = t["frameTable"]; fs = ft["schema"]; fdata = ft["data"]
    stk = t["stackTable"]; ss = stk["schema"]; sdata = stk["data"]
    sam = t["samples"]; sams = sam["schema"]; samdata = sam["data"]
    ti_idx = sams.get("time", 0)

    def frame_loc(fi):
        if fi is None: return "?"
        row = fdata[fi]
        li = row[fs.get("location", 0)]
        return strings[li] if isinstance(li, int) and 0 <= li < len(strings) else str(li)

    def stack_of(sidx):
        if sidx is None or sidx < 0: return []
        out = []
        seen = set()
        s = sidx
        while s is not None and s >= 0 and s not in seen and s < len(sdata):
            seen.add(s)
            row = sdata[s]
            fi = row[ss.get("frame", 1)]
            out.append(frame_loc(fi))
            s = row[ss.get("prefix", 0)]
        return out

    counts = Counter()
    total = 0
    for row in samdata:
        if not isinstance(row, list): continue
        tval = row[ti_idx] if ti_idx < len(row) else None
        if not isinstance(tval,(int,float)): continue
        if w0 <= tval <= w1:
            total += 1
            stkidx = row[sams.get("stack", 1)] if len(row) > 1 else None
            stack = stack_of(stkidx)
            # collect the "layout-ish" frames: any frame with Reflow/Frame/Table/Style/CSS
            for f in stack:
                if any(k in f for k in ["Reflow","Frame","Table","Style","CSS","Layout","Flush"]):
                    counts[f] += 1
    print(f"samples in window: {total}")
    for f,c in counts.most_common(45):
        print(f"  {c:5d}  {f[:130]}")

if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5]))

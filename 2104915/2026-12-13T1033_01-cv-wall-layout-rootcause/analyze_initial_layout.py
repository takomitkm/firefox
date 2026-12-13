"""Analyze the initial-layout window of a Firefox profile.

Determines, for the largest initial-layout long task:
- Which Reflow/Reflow-style functions are on the stack (nsBlockFrame::Reflow,
  nsTableWrapperFrame::Reflow, nsTableFrame::Reflow, nsTableRowFrame::Reflow,
  nsCSSFrameConstructor / frame construction).
- Whether content-visibility-related functions appear.
- The call path that reaches the table reflows.

Usage: python analyze_initial_layout.py <profile.json> <w0_ms> <w1_ms>
"""
import json
import sys
from collections import Counter

def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def find_content_process(prof):
    for pi, proc in enumerate(prof.get("processes", [])):
        for t in proc.get("threads", []):
            st = t.get("stringTable") or []
            if any("nsTableFrame" in s or "nsBlockFrame" in s for s in st):
                return pi, t
    return None, None

def main(path, w0, w1):
    prof = load(path)
    pi, t = find_content_process(prof)
    if t is None:
        print("NO content process with layout strings")
        return
    strings = t["stringTable"]
    ft = t["frameTable"]; fs = ft["schema"]; fdata = ft["data"]
    stk = t["stackTable"]; ss = stk["schema"]; sdata = stk["data"]
    sam = t["samples"]; sams = sam["schema"]; samdata = sam["data"]
    # time field index
    ti = sams.get("time", 0)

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

    # Collect samples in window
    inwin = []
    for si, row in enumerate(samdata):
        tval = row[ti] if isinstance(row, list) else None
        if tval is None: continue
        if w0 <= tval <= w1:
            inwin.append((tval, si, row))
    print(f"samples in [{w0},{w1}]: {len(inwin)}")

    reflow_names = ["nsBlockFrame::Reflow", "nsTableWrapperFrame::Reflow",
                    "nsTableFrame::Reflow", "nsTableRowFrame::Reflow",
                    "nsTableColFrame", "nsTableCaptionFrame",
                    "nsCSSFrameConstructor", "Reflow", "nsBlockReflowState",
                    "ContentVisibility", "content-visibility", "IsContentRelevant",
                    "HidesContent", "DetermineProximityToViewport"]

    counts = Counter()
    path_via_table = Counter()  # the parent-frame that reflowed a table
    # For each sample, walk stack to find the deepest reflow and the chain
    for tval, si, row in inwin:
        stkidx = row[sams.get("stack", 1)] if len(row) > 1 else None
        stack = stack_of(stkidx)
        # find any reflow frames present
        present = [f for f in stack if any(n in f for n in reflow_names)]
        for f in present:
            counts[f] += 1
        # record the full path when a table reflow is in the stack
        if any("nsTable" in f for f in stack):
            # find index of the deepest nsTable* reflow
            idx = next((i for i,f in enumerate(stack) if "nsTable" in f and "::Reflow" in f), None)
            if idx is not None:
                # capture up to 6 frames from that table reflow upward
                chain = stack[idx:idx+8]
                path_via_table[" <- ".join(c.split("(")[0] for c in chain[:6])] += 1

    print("\n=== Reflow/frame-construction function sample counts (in window) ===")
    for f, c in counts.most_common():
        print(f"  {c:5d}  {f}")

    print("\n=== Call chains reaching a nsTable*::Reflow (top 15) ===")
    for chain, c in path_via_table.most_common(15):
        print(f"  {c:5d}  {chain}")

if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]), float(sys.argv[3]))

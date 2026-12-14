#!/usr/bin/env python3
"""Begin/end pairing audit for the diagnostic patch markers.

Extracts MarkerOpEvent/MarkerFamilyEvent/MarkerHandlerEvent/MarkerTaskEvent
event names in source order and checks every *-begin has a matching *-end or an
explicit skip/fail/cancel/reject variant on all reachable paths (approximate:
textual, per function).
"""
import re
from collections import defaultdict
from pathlib import Path

MOD = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic/patch-tree/mod")
FILES = [
    "gfx/thebes/gfxPlatformFontList.cpp",
    "gfx/thebes/gfxDWriteFontList.cpp",
    "gfx/thebes/SharedFontList.cpp",
    "dom/ipc/ContentParent.cpp",
    "ipc/glue/MessageChannel.cpp",
]
EV_RE = re.compile(r'"([a-z][a-z0-9-]*(?:begin|end|skip|fail|cancel|reject|no-collection|no-dispatch-context|repost|complete|enter|exit|returned|stale-generation|range-done|shutdown|shared|merged|present|already))"')

for rel in FILES:
    text = (MOD / rel).read_text(encoding="utf-8")
    events = EV_RE.findall(text)
    begins = [e for e in events if e.endswith("-begin")]
    ends = [e for e in events if e.endswith("-end")]
    unmatched = defaultdict(list)
    for b in begins:
        stem = b[:-6]  # strip -begin
        # matched if some end/skip/fail shares the prefix stem
        if not any((e == stem + "-end" or e.startswith(stem)) for e in ends):
            unmatched["NO_END"].append(b)
        else:
            pass
    print(f"\n=== {rel} ===")
    print("begin events:", sorted(set(begins)))
    print("end/terminal events:", sorted(set(ends)))
    # specifically check create-face / cmap-table / dwrite-enum / publish / aggregate
    for stem in ("create-face", "cmap-table", "dwrite-enum", "sync-send", "publish",
                 "aggregate", "enumerate", "init", "handler", "eager-face", "readcmap",
                 "copy-fonttable"):
        b = sum(1 for e in events if e == stem + "-begin")
        e = sum(1 for x in events if x == stem + "-end" or x.startswith(stem + "-") and (x.endswith("end") or x in (stem+"-skip", stem+"-fail")))
        if b or e:
            print(f"  {stem}: begin={b} end={e} {'OK' if b==e else 'MISMATCH?'}")

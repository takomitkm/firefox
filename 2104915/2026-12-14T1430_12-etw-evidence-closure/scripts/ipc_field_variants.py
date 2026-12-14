#!/usr/bin/env python3
"""Case-insensitive search across ALL Firefox-provider events for any IPC payload
field name; also confirm TDH decoded OTHER typed payloads (proves decoder works)."""
import re
import sys
from collections import Counter
from pathlib import Path
TRACE = Path(sys.argv[1]); LABEL = sys.argv[2]
FF = "c923f508-96e4-5515-e32c-7539d1b10504"
RX = re.compile(r'<Data Name="([^"]*)"', re.I)
IPC = {"otherpid","messageseqno","messagetype","side","direction","phase","sync","threadid"}
ipc_hits = Counter()
all_fields = Counter()
with TRACE.open("r", encoding="utf-8", errors="replace") as f:
    block = None
    for line in f:
        if block is None:
            if line.lstrip().startswith("<Event"): block = line
            continue
        block += line
        if line.lstrip().startswith("</Event>"):
            if FF in block:
                names = [m.group(1).strip().lower() for m in RX.finditer(block)]
                for n in names: all_fields[n] += 1
                for n in names:
                    if n in IPC: ipc_hits[n] += 1
            block = None
print(f"[{LABEL}] IPC-payload field-name occurrences (case-insensitive, ALL pids):", dict(ipc_hits) or "NONE")
print(f"[{LABEL}] full field-name inventory:", dict(all_fields.most_common(40)))

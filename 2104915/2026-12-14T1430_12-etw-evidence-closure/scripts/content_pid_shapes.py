#!/usr/bin/env python3
"""Full-trace Firefox-provider shape inventory restricted to one content PID."""
import re
import sys
from collections import Counter
from pathlib import Path
TRACE = Path(sys.argv[1]); PID = sys.argv[2]
FF = "c923f508-96e4-5515-e32c-7539d1b10504"
RX_PID = re.compile(r'ProcessID="(\d+)"')
RX_DATA = re.compile(r'<Data Name="([^"]*)"[^>]*>(.*?)</Data>')
c = Counter()
with TRACE.open("r", encoding="utf-8", errors="replace") as f:
    block = None
    for line in f:
        if block is None:
            if line.lstrip().startswith("<Event"): block = line
            continue
        block += line
        if line.lstrip().startswith("</Event>"):
            if FF in block:
                pm = RX_PID.search(block)
                if pm and pm.group(1) == PID:
                    data = {m.group(1).strip(): "" for m in RX_DATA.finditer(block)}
                    c[tuple(sorted(data.keys()))] += 1
            block = None
print(PID, "shapes:", len(c))
for k, v in c.most_common(12):
    print(f"  {v:7d} {k}")

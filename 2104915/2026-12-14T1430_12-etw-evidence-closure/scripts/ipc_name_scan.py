#!/usr/bin/env python3
"""Find every Firefox-provider event with MarkerName=='IPC' (the ipcmessages marker),
dump its full payload field set for our pids. Proves whether rich IPCMarker
events reach ETW."""
import re
import sys
from collections import Counter
from pathlib import Path
TRACE = Path(sys.argv[1]); LABEL = sys.argv[2]
FF = "c923f508-96e4-5515-e32c-7539d1b10504"
RX_PID = re.compile(r'ProcessID="(\d+)"')
RX_MN = re.compile(r'<Data Name="MarkerName"[^>]*>([^<]*)</Data>')
RX_DATA = re.compile(r'<Data Name="([^"]*)"[^>]*>(.*?)</Data>')
names = Counter()
ipc_shapes = Counter()
ipc_sample = None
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
                mn = RX_MN.search(block)
                if mn:
                    names[mn.group(1)] += 1
                    if mn.group(1) == "IPC":
                        data = {m.group(1).strip(): m.group(2).strip() for m in RX_DATA.finditer(block)}
                        ipc_shapes[tuple(sorted(data.keys()))] += 1
                        if ipc_sample is None and pm and pm.group(1) in ("25436","11248","37940","33168"):
                            ipc_sample = {"pid": pm.group(1), **data}
            block = None
print(f"[{LABEL}] total 'IPC' MarkerName events:", sum(ipc_shapes.values()))
for k, v in ipc_shapes.most_common(5):
    print(f"   {v:6d} {k}")
if ipc_sample:
    print("   sample:", ipc_sample)
print(f"[{LABEL}] top MarkerNames:", names.most_common(10))

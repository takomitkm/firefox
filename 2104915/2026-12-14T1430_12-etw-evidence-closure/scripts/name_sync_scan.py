#!/usr/bin/env python3
"""Scan full trace XML: for OUR pids, list every Firefox-provider event whose
payload contains a 'sync' Data field, with full payload. Proves which marker
type carries 'sync' and whether any IPCMarker-shaped event exists for us."""
import re
import sys
from collections import Counter
from pathlib import Path

TRACE = Path(sys.argv[1])
PIDS = {"25436", "11248"}
FF = "c923f508-96e4-5515-e32c-7539d1b10504"
RX_PID = re.compile(r'ProcessID="(\d+)"')
RX_TID = re.compile(r'ThreadID="(\d+)"')
RX_TIME = re.compile(r'SystemTime="([^"]+)"')
RX_DATA = re.compile(r'<Data Name="([^"]*)"[^>]*>(.*?)</Data>')

found = Counter()
samples = {}
ipcish = Counter()
with TRACE.open("r", encoding="utf-8", errors="replace") as f:
    block = None
    for line in f:
        if block is None:
            if line.lstrip().startswith("<Event"):
                block = line
            continue
        block += line
        if line.lstrip().startswith("</Event>"):
            if FF in block:
                pm = RX_PID.search(block)
                if pm and pm.group(1) in PIDS:
                    data = {m.group(1).strip(): m.group(2).strip()
                            for m in RX_DATA.finditer(block)}
                    if "sync" in data:
                        key = (data.get("MarkerName", ""), tuple(sorted(data.keys())))
                        found[key] += 1
                        if key not in samples:
                            tm = RX_TIME.search(block)
                            samples[key] = {"SystemTime": tm.group(1) if tm else "",
                                            "pid": pm.group(1),
                                            "tid": RX_TID.search(block).group(1) if RX_TID.search(block) else "",
                                            **data}
                    if {"otherPid", "messageSeqno", "messageType", "direction",
                        "side", "phase"} & set(data.keys()):
                        ipcish[tuple(sorted(data.keys()))] += 1
            block = None
print("events with 'sync' field (our pids):")
for k, v in found.most_common(10):
    print(f"  {v:6d} {k[0]!r} fields={k[1]}")
print("sample:", samples.get(next(iter(found)) if found else None))
print("IPCMarker-shaped (otherPid/messageSeqno/...) events:", sum(ipcish.values()), dict(ipcish))

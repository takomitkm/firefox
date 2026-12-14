#!/usr/bin/env python3
"""Scan a tracerpt XML for PContent::Msg_InitializeFamily markers and count by
PID, independently of any PID filter. Args: <trace.csv> <label>."""
import re
import sys
from collections import Counter
from pathlib import Path

TRACE = Path(sys.argv[1])
FF = "c923f508-96e4-5515-e32c-7539d1b10504"
RX_PID = re.compile(r'ProcessID="(\d+)"')
RX_DATA_MARKER = re.compile(r'<Data Name="MarkerName"[^>]*>([^<]*)</Data>')
RX_PHASE = re.compile(r'<Data Name="Phase"[^>]*>([^<]*)</Data>')

c = Counter()
tot = Counter()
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
                m = RX_PID.search(block)
                pid = m.group(1) if m else "?"
                tot[pid] += 1
                mm = RX_DATA_MARKER.search(block)
                if mm and "InitializeFamily" in mm.group(1):
                    ph = RX_PHASE.search(block)
                    c[(pid, ph.group(1) if ph else "?")] += 1
            block = None
print(f"[{sys.argv[2]}] provider events by pid (top): {tot.most_common(10)} total={sum(tot.values())}")
print(f"[{sys.argv[2]}] InitializeFamily markers per (pid,phase): {dict(c)}")

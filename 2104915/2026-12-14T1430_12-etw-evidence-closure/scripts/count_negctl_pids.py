#!/usr/bin/env python3
"""Count Mozilla.FirefoxTraceLogger events by ProcessID in the negctl XML."""
import re
from collections import Counter
from pathlib import Path

TRACE = Path(r"S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/etl/dpneg/trace.csv")
FF = "c923f508-96e4-5515-e32c-7539d1b10504"
RX_PID = re.compile(r'ProcessID="(\d+)"')
c = Counter()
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
                c[m.group(1) if m else "?"] += 1
            block = None
print("provider events by pid:", c.most_common(12), "total", sum(c.values()))

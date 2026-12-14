#!/usr/bin/env python3
"""Count decoded events by provider for a tracerpt XML file (streaming)."""
import sys
from collections import Counter
from pathlib import Path

p = Path(sys.argv[1])
c = Counter()
with p.open("r", encoding="utf-8", errors="replace") as f:
    for line in f:
        if "Provider Name=" in line or "Provider Guid=" in line:
            if "c923f508-96e4-5515-e32c" in line.lower():
                c["Mozilla.FirefoxTraceLogger"] += 1
            elif "9e814aad-3204-11d2" in line.lower():
                c["WindowsKernelTrace"] += 1
            else:
                c["other"] += 1
print(p.name, dict(c))
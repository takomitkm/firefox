#!/usr/bin/env python3
"""Fetch exact-REV profiler marker API headers into the diagnostic workspace (read-only evidence)."""
import urllib.request
from pathlib import Path

REV = "37cde210054934bf909a7b6bb83a4c3e51441d0f"
BASE = "https://hg.mozilla.org/mozilla-central/raw-file/" + REV + "/"
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic/patch-tree")
FILES = [
    "tools/profiler/public/ProfilerMarkers.h",
    "tools/profiler/public/ProfilerMarkerTypes.h",
    "tools/profiler/core/ProfilerMarkers.cpp",
    "mozglue/baseprofiler/public/BaseProfilerMarkers.h",
    "mfbt/TimeStamp.h",
]
PROXY = urllib.request.ProxyHandler({"http": "http://127.0.0.1:7897", "https": "http://127.0.0.1:7897"})
OPENER = urllib.request.build_opener(PROXY)


def main() -> None:
    for rel in FILES:
        try:
            data = OPENER.open(BASE + rel, timeout=90).read()
            p = OUT / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            print(f"OK {rel} {len(data)} bytes")
        except Exception as e:
            print(f"FAIL {rel}: {e}")


if __name__ == "__main__":
    main()

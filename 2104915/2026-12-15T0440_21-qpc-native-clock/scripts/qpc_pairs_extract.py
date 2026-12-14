#!/usr/bin/env python3
"""Extract FF-provider (c923f508) header SystemTime vs payload QPC fields from r1 ETL.

Read-only. Writes a compact JSON of pairs for regression. ISO offset is parsed
literally here; the bias question is resolved separately from the ETL header.
"""
from pathlib import Path
import datetime as dt
import json
import re

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
F = WS / "etl/b1-warm-r1-decoded/trace.xml"
FF = "c923f508-96e4-5515-e32c-7539d1b10504"
RX_T = re.compile(r'<TimeCreated[^>]*SystemTime="([^"]*)"')
RX_D = re.compile(r'<Data Name="([^"]*)"[^>]*>(.*?)</Data>')
RX_EX = re.compile(r'<Execution[^>]*ProcessID="(\d+)"')
EPOCH_1601_100NS = 11644473600 * 10_000_000


def iso_filetime(s):
    """Parse ISO with its literal offset to absolute 100ns FILETIME."""
    d = dt.datetime.fromisoformat(s)
    return int(d.timestamp() * 10_000_000) + EPOCH_1601_100NS


out = []
with F.open("r", encoding="utf-8", errors="replace") as fh:
    block = None
    for line in fh:
        if block is None:
            if line.lstrip().startswith("<Event"):
                block = line
            continue
        block += line
        if not line.lstrip().startswith("</Event>"):
            continue
        text = block
        block = None
        if FF not in text:
            continue
        tm = RX_T.search(text)
        if not tm:
            continue
        d = {k.strip(): v.strip() for k, v in RX_D.findall(text)}
        ex = RX_EX.search(text)
        st = d.get("StartTime", "")
        en = d.get("EndTime", "")
        ft = iso_filetime(tm.group(1))
        out.append({
            "ft": ft,
            "start": int(st) if st.isdigit() else 0,
            "end": int(en) if en.isdigit() else 0,
            "pid": int(ex.group(1)) if ex else 0,
            "marker": d.get("MarkerName", ""),
        })
(WS / "reports/qpc-pairs-r1.json").write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
print("pairs:", len(out), "bytes:", (WS / "reports/qpc-pairs-r1.json").stat().st_size)

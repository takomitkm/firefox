#!/usr/bin/env python3
"""Read-only ETL header dump from tracerpt XML for all three B1 warm runs."""
from pathlib import Path
import re

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
RX_D = re.compile(r'<Data Name="([^"]*)"[^>]*>(.*?)</Data>')
RX_T = re.compile(r'<TimeCreated[^>]*SystemTime="([^"]*)"')
RX_CTX = re.compile(r'<ClientContext[^>]*>(.*?)</ClientContext>', re.S)

for tag in ("b1-warm-r1", "b1-warm-r2", "b1-warm-r3"):
    p = WS / "etl" / f"{tag}-decoded" / "trace.xml"
    print("=" * 80)
    print(tag, p.stat().st_size, "bytes")
    with p.open("r", encoding="utf-8", errors="replace") as fh:
        block = []
        for line in fh:
            block.append(line)
            if not line.lstrip().startswith("</Event>"):
                continue
            text = "".join(block)
            d = {k.strip(): v.strip() for k, v in RX_D.findall(text)}
            tm = RX_T.search(text)
            ctx = RX_CTX.search(text)
            print("SystemTime:", tm.group(1) if tm else "")
            print("ClientContext:", ctx.group(1).strip() if ctx else "(none)")
            for k in ("Version", "ProviderVersion", "NumberOfProcessors", "EndTime",
                      "TimerResolution", "LogFileMode", "CPUSpeed", "BootTime",
                      "PerfFreq", "StartTime", "ReservedFlags", "SessionNameString",
                      "LogFileNameString", "EventsLost", "BuffersLost"):
                print(f"  {k}: {d.get(k, '(absent)')}")
            break

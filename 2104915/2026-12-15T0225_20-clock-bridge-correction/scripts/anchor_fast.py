#!/usr/bin/env python3
"""Lightweight anchor B scan: find ProcessStart event for a given PID without
full Event-block regex; read lines and buffer only small windows."""
from pathlib import Path
import datetime as dt
import json
import re

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
RUNS = {"b1-warm-r1": 39620, "b1-warm-r2": 34284, "b1-warm-r3": 36440}
RX_T = re.compile(r'<TimeCreated[^>]*SystemTime="([^"]*)"')
RX_PID = re.compile(r'<Data Name="ProcessId">\s*(0x[0-9A-Fa-f]+|\d+)')


def unix_ms(iso):
    return dt.datetime.fromisoformat(iso.replace("+07:59", "+08:00")).timestamp() * 1000.0


out = {}
for tag, pid in RUNS.items():
    found = []
    buf = []
    with (WS / "etl" / f"{tag}-decoded" / "trace.xml").open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.lstrip().startswith("<Event"):
                buf = [line]
            elif buf:
                buf.append(line)
                if line.lstrip().startswith("</Event>"):
                    block = "".join(buf)
                    buf = []
                    if "firefox.exe" not in block or "Opcode>Start<" not in block:
                        continue
                    m = RX_PID.search(block)
                    t = RX_T.search(block)
                    if m and t:
                        v = m.group(1)
                        v = int(v, 16) if v.lower().startswith("0x") else int(v)
                        if v == pid:
                            found.append(unix_ms(t.group(1)))
    prof = json.loads((WS / "etl" / f"profile-{tag}.json").read_text(encoding="utf-8"))
    meta = prof["meta"]["startTime"]
    out[tag] = {"meta_start": meta, "process_start_etw": found}
    print(tag, "PID", pid, "meta", f"{meta:.3f}", "ETW ProcessStart:", [f"{t:.3f}" for t in found],
          "residual:", [f"{meta-t:+.3f}ms" for t in found])
(WS / "reports" / "b1-anchor-processstart.json").write_text(
    json.dumps(out, indent=1), encoding="utf-8")

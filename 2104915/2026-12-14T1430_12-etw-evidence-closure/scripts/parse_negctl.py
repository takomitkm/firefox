#!/usr/bin/env python3
"""Stream-parse the negctl tracerpt XML for Mozilla.FirefoxTraceLogger events
for our PIDs (18488, 37940) -> compact CSV for gate analysis.

Two-phase: collect rows in memory (expected ~tens of thousands), then write with
the union of all keys. Avoids DictWriter field-order surprises.
"""
import csv
import re
from collections import Counter
from pathlib import Path

TRACE = Path(r"S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/etl/dpneg/trace.csv")
OUT = Path(r"S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/etl/dpneg-parsed/firefox_events.csv")
PIDS = {"18488", "37940"}
FF = "c923f508-96e4-5515-e32c-7539d1b10504"
RX_PID = re.compile(r'ProcessID="(\d+)"')
RX_TID = re.compile(r'ThreadID="(\d+)"')
RX_TIME = re.compile(r'SystemTime="([^"]+)"')
RX_DATA = re.compile(r'<Data Name="([^"]*)"[^>]*>(.*?)</Data>')
RX_TASK = re.compile(r"<Task>([^<]+)</Task>")
RX_OPR = re.compile(r"<RenderingInfo.*?<Opcode>([^<]+)</Opcode>", re.S)
BASE = ["SystemTime", "ProcessId", "ThreadId", "Task"]


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    tasks = Counter()
    names = Counter()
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
                        tm = RX_TID.search(block)
                        sm = RX_TIME.search(block)
                        tk = RX_TASK.search(block)
                        opr = RX_OPR.search(block)
                        data = {m.group(1).strip(): m.group(2).strip()
                                for m in RX_DATA.finditer(block)}
                        row = {"SystemTime": sm.group(1) if sm else "",
                               "ProcessId": pm.group(1),
                               "ThreadId": tm.group(1) if tm else "",
                               "Task": (tk.group(1) if tk else
                                        (opr.group(1).strip() if opr else ""))}
                        row.update(data)
                        rows.append(row)
                        tasks[row["Task"]] += 1
                        nm = data.get("MarkerName") or data.get("Name") or ""
                        names[nm] += 1
                block = None
    keys = BASE + sorted({k for r in rows for k in r if k not in BASE})
    with OUT.open("w", encoding="utf-8", newline="") as out:
        w = csv.DictWriter(out, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print("rows:", len(rows))
    print("tasks:", tasks.most_common(10))
    print("names:", names.most_common(10))


if __name__ == "__main__":
    main()

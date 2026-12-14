#!/usr/bin/env python3
"""Stream-parse tracerpt XML for ALL relevant kernel events:
- FileIo Create/Read/Close (OpenPath)
- HardFault / PageFault (TThreadId in payload)
- CSwitch / ReadyThread (TThreadId in payload)
Map thread ids -> PID via Firefox event Execution fields; for kernel-only events
use TThreadId payload. Output compact CSV.
"""
import csv
import re
import sys
from pathlib import Path

TRACE = Path(sys.argv[1])
OUT = Path(sys.argv[2])
FF_CSV = Path(sys.argv[3])  # existing firefox_events.csv, to build tid->pid map

FF = "Mozilla.FirefoxTraceLogger"
KERN = "9e814aad-3204-11d2-9a82-006008a86939"
RX_PID = re.compile(r'ProcessID="(\d+)"')
RX_TID = re.compile(r'ThreadID="(\d+)"')
RX_TIME = re.compile(r'SystemTime="([^"]+)"')
RX_DATA = re.compile(r'<Data Name="([^"]*)"[^>]*>(.*?)</Data>')
RX_OPR = re.compile(r"<RenderingInfo.*?<Opcode>([^<]+)</Opcode>", re.S)
RX_TASKR = re.compile(r"<RenderingInfo.*?<Task>([^<]+)</Task>", re.S)
RX_TTID = re.compile(r'<Data Name="TThreadId">0x([0-9A-Fa-f]+)</Data>')


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    # tid -> pid from Firefox event headers
    tmap = {}
    with FF_CSV.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            tmap[int(r["ThreadId"])] = int(r["ProcessId"])

    kern = []
    with TRACE.open("r", encoding="utf-8", errors="replace") as f:
        block = None
        for line in f:
            if block is None:
                if line.lstrip().startswith("<Event"):
                    block = line
                continue
            block += line
            if line.lstrip().startswith("</Event>"):
                if KERN in block:
                    om = RX_OPR.search(block)
                    name = om.group(1).strip() if om else ""
                    if name in ("FileIo", "HardFault", "CSwitch", "ReadyThread", "VirtualAlloc"):
                        tm = RX_TIME.search(block)
                        d = {m.group(1).strip(): m.group(2).strip() for m in RX_DATA.finditer(block)}
                        # header pid/tid are 0xffffffff for kernel events; use payload TTID
                        tid = None
                        tt = RX_TTID.search(block)
                        if tt:
                            tid = int(tt.group(1), 16)
                        pid = tmap.get(tid, "") if tid is not None else ""
                        kern.append({"SystemTime": tm.group(1) if tm else "",
                                     "ProcessId": pid,
                                     "ThreadId": str(tid) if tid is not None else "",
                                     "Name": name, "Data": d})
                block = None
    keys = set()
    for r in kern:
        keys.update(r["Data"].keys())
    cols = ["SystemTime", "ProcessId", "ThreadId", "Name"] + sorted(keys)
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in kern:
            row = {k: r.get(k, "") for k in cols[:4]}
            row.update(r["Data"])
            w.writerow(row)
    from collections import Counter
    print(f"kernel rows={len(kern)} by name={Counter(r['Name'] for r in kern).most_common()} -> {OUT}", flush=True)
    print(f"by pid={Counter(r['ProcessId'] for r in kern).most_common(12)}", flush=True)


if __name__ == "__main__":
    main()
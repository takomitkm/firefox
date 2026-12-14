#!/usr/bin/env python3
"""Stream-parse tracerpt XML: Firefox-provider events for target PIDs + kernel I/O/CSwitch/PF."""
import csv
import re
import sys
from pathlib import Path

TRACE = Path(sys.argv[1])
OUTDIR = Path(sys.argv[2])
PIDS = {int(x) for x in sys.argv[3].split(",")}

PROV_FF = "Mozilla.FirefoxTraceLogger"
KERN_GUID = "9e814aad-3204-11d2-9a82-006008a86939"

RX_PID = re.compile(r'ProcessID="(\d+)"')
RX_TID = re.compile(r'ThreadID="(\d+)"')
RX_TIME = re.compile(r'SystemTime="([^"]+)"')
RX_DATA = re.compile(r'<Data Name="([^"]*)"[^>]*>(.*?)</Data>')
RX_TASK = re.compile(r"<Task>(.*?)</Task>")
RX_OPN = re.compile(r"<Opcode[^>]*>([A-Za-z][^<]*)</Opcode>")

KERNEL_KEEP = ("FileIo", "HardFault", "Pagefault", "CSwitch", "DiskIo", "ReadyThread",
               "ImageLoad", "VAMap", "VirtualAlloc", "Create", "Read", "Write", "Close",
               "FlushBuffers", "Map", "Unmap")


def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    ff = []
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
                if PROV_FF in block:
                    pidm = RX_PID.search(block)
                    if pidm and int(pidm.group(1)) in PIDS:
                        d = {m.group(1).strip(): m.group(2).strip() for m in RX_DATA.finditer(block)}
                        tm = RX_TIME.search(block)
                        tt = RX_TID.search(block)
                        task = d.get("MarkerName") or (RX_TASK.search(block).group(1) if RX_TASK.search(block) else "")
                        ff.append([tm.group(1) if tm else "", pidm.group(1),
                                   tt.group(1) if tt else "", task,
                                   d.get("StartTime", ""), d.get("EndTime", ""),
                                   d.get("Phase", ""), d.get("CategoryPair", ""),
                                   d.get("MarkerName", "")])
                elif KERN_GUID in block:
                    pidm = RX_PID.search(block)
                    if pidm and int(pidm.group(1)) in PIDS:
                        op = RX_OPN.search(block)
                        tk = RX_TASK.search(block)
                        nm = op.group(1).strip() if op else (tk.group(1).strip() if tk else "")
                        if nm and any(k in nm for k in KERNEL_KEEP):
                            tm = RX_TIME.search(block)
                            tt = RX_TID.search(block)
                            d = {m.group(1).strip(): m.group(2).strip() for m in RX_DATA.finditer(block)}
                            kern.append([tm.group(1) if tm else "", pidm.group(1),
                                         tt.group(1) if tt else "", nm, d])
                block = None
    with (OUTDIR / "firefox_events.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["SystemTime", "ProcessId", "ThreadId", "Task", "StartTime",
                    "EndTime", "Phase", "CategoryPair", "MarkerName"])
        w.writerows(ff)
    keys = set()
    for r in kern:
        keys.update(r[4].keys())
    with (OUTDIR / "kernel_events.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        cols = ["SystemTime", "ProcessId", "ThreadId", "Name"] + sorted(keys)
        w.writerow(cols)
        for r in kern:
            row = r[:4]
            row += [r[4].get(k, "") for k in sorted(keys)]
            w.writerow(row)
    print(f"firefox={len(ff)} kernel={len(kern)} -> {OUTDIR}", flush=True)


if __name__ == "__main__":
    main()
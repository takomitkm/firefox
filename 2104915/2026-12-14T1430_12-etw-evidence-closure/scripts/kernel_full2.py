#!/usr/bin/env python3
"""One-pass kernel extractor keyed on the RenderingInfo opcode NAME (not the
numeric header opcode), capturing everything Sections 3 & 4 need:

  fileio    : Task=FileIo, opcode in Create/Name/Read/Write/Close/Delete/...
              -> FileObject, FileName/OpenPath, IrpPtr, IoSize, TThreadId
  hardfault : opcode HardFault -> FileObject, ReadOffset, ByteCount, TThreadId
  cswitch   : opcode CSwitch   -> OldThread*/NewThread*/WaitReason/WaitMode
  ready     : opcode ReadyThread -> TThreadId, (wait reason if present)
  lifecycle : Task Process/Thread Start/End -> ProcessId, TThreadId, time

The existing parse_kernel.py matched on ("FileIo","HardFault","CSwitch",
"ReadyThread","VirtualAlloc") but the per-operation FileIo detail (Create/Name/
Read/Close) is carried in a NESTED opcode/verb, and it never captured the
"Name" rundown event (FileObject->FileName), which is why HardFault FileObjects
had no path match. This script captures the Name events explicitly.

Usage: python kernel_full2.py <trace.xml> <outdir>
"""
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

TRACE = Path(sys.argv[1])
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

KERN = "9e814aad-3204-11d2-9a82-006008a86939"
RX_PID = re.compile(r'ProcessID="(\d+)"')
RX_TID = re.compile(r'ThreadID="(\d+)"')
RX_TIME = re.compile(r'SystemTime="([^"]+)"')
RX_OPN = re.compile(r"<RenderingInfo.*?<Opcode>([^<]+)</Opcode>", re.S)
RX_TASK = re.compile(r"<RenderingInfo.*?<Task>([^<]+)</Task>", re.S)
RX_DATA = re.compile(r'<Data Name="([^"]*)"[^>]*>(.*?)</Data>')

FILEIO_OPS = {"Create", "Delete", "EnumerateDirectory", "Query", "Rename",
              "Open", "Close", "FlushBuffers", "QuerySecurity", "SetSecurity",
              "FSCTL", "Read", "Write", "ReadWrite", "Name", "Information",
              "SetDelete", "FileRundown", "QueryInfo", "SetInfo",
              "OperationStart", "OperationEnd", "Cleanup"}
LIFE_OPS = {"Start", "End", "DCStart", "DCEnd"}


def fields(block: str):
    return {m.group(1).strip(): m.group(2).strip() for m in RX_DATA.finditer(block)}


def main() -> None:
    groups = defaultdict(list)
    names = Counter()
    with TRACE.open("r", encoding="utf-8", errors="replace") as f:
        block = None
        for line in f:
            if block is None:
                if line.lstrip().startswith("<Event"):
                    block = line
                continue
            block += line
            if not line.lstrip().startswith("</Event>"):
                continue
            if KERN in block:
                opm = RX_OPN.search(block)
                op = opm.group(1).strip() if opm else ""
                tk = RX_TASK.search(block)
                task = tk.group(1).strip() if tk else ""
                ttm = RX_TIME.search(block)
                stm = ttm.group(1) if ttm else ""
                ptm = RX_PID.search(block)
                tdtm = RX_TID.search(block)
                pid = ptm.group(1) if ptm else ""
                tid = tdtm.group(1) if tdtm else ""
                names[(task, op)] += 1
                if op in FILEIO_OPS or task == "FileIo":
                    groups["fileio"].append({"SystemTime": stm, "ProcessId": pid,
                                             "ThreadId": tid, "Opcode": op, **fields(block)})
                elif op in ("HardFault", "PageFaultValid", "DemandZero") or "Fault" in op:
                    groups["hardfault"].append({"SystemTime": stm, "ProcessId": pid,
                                                "ThreadId": tid, "Opcode": op, **fields(block)})
                elif op == "CSwitch":
                    groups["cswitch"].append({"SystemTime": stm, "ProcessId": pid,
                                              "ThreadId": tid, **fields(block)})
                elif op == "ReadyThread":
                    groups["ready"].append({"SystemTime": stm, "ProcessId": pid,
                                            "ThreadId": tid, **fields(block)})
                elif op in LIFE_OPS:
                    d = fields(block)
                    is_thread = ("TThreadId" in d or "ThreadName" in d
                                 or "BasePriority" in d or "StartAddress" in d
                                 or "Stack" in d)
                    groups["lifecycle"].append({"SystemTime": stm, "ProcessId": pid,
                                                "ThreadId": tid,
                                                "Task": "Thread" if is_thread else "Process",
                                                "Opcode": op, **d})
            block = None

    with (OUT / "task_opcode_counts.txt").open("w", encoding="utf-8") as f:
        for (t, o), n in names.most_common(80):
            f.write(f"{n:9d}  Task={t!r} Opcode={o!r}\n")

    for gname, rows in groups.items():
        if not rows:
            continue
        base = ["SystemTime", "Opcode", "Task", "ProcessId", "ThreadId"]
        extra = sorted({k for r in rows for k in r if k not in base})
        with (OUT / f"{gname}.csv").open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=base + extra, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                r.setdefault("ProcessId", "")
                r.setdefault("ThreadId", "")
                w.writerow(r)
        print(f"{gname}: {len(rows)} rows cols={base + extra}")
    print("cswitch present:", bool(groups.get("cswitch")))
    print("fileio FileRundown rows:", sum(1 for r in groups.get("fileio", []) if r.get("Opcode") == "FileRundown"))
    print("lifecycle rows:", len(groups.get("lifecycle", [])))


if __name__ == "__main__":
    main()

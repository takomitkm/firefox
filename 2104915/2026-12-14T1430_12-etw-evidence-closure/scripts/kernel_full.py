#!/usr/bin/env python3
"""Comprehensive single-pass kernel extractor for one tracerpt XML.

Unlike parse_kernel.py (which keyed on <Opcode> only and so dropped the
Task=FileIo / Opcode=Name rundown events), this keys on the combination of
RenderingInfo Task + Opcode + Verb, and captures EVERY field the event carries.
Emits one CSV per logical group so downstream Section 3/4 mapping is easy.

Usage: python kernel_full.py <trace.xml> <outdir>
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
RX = {
    "pid": re.compile(r'ProcessID="(\d+)"'),
    "tid": re.compile(r'ThreadID="(\d+)"'),
    "time": re.compile(r'SystemTime="([^"]+)"'),
    "task": re.compile(r"<Task>([^<]+)</Task>"),
    "opcode": re.compile(r"<Opcode[^>]*>([^<]+)</Opcode>"),
    "verb": re.compile(r"<Verb[^>]*>([^<]+)</Verb>"),
    "data": re.compile(r'<Data Name="([^"]*)"[^>]*>(.*?)</Data>'),
}
# RenderingInfo may put Opcode/Task before the closing Event; we parse them
# across the whole block.


def parse(block: str):
    out = {}
    for k, rx in RX.items():
        if k == "data":
            continue
        m = rx.search(block)
        out[k] = m.group(1) if m else ""
    out["data"] = {m.group(1).strip(): m.group(2).strip() for m in RX["data"].finditer(block)}
    return out


def main() -> None:
    groups = defaultdict(list)   # group -> list of (row dict)
    seen = Counter()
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
                p = parse(block)
                task = p["task"].strip()
                op = p["opcode"].strip()
                d = p["data"]
                if task == "FileIo":
                    groups["fileio"].append({"SystemTime": p["time"], "ProcessId": p["pid"],
                                              "ThreadId": p["tid"], "Opcode": op, **d})
                elif task in ("Process", "Thread"):
                    groups["lifecycle"].append({"SystemTime": p["time"], "ProcessId": p["pid"],
                                                "ThreadId": p["tid"], "Task": task, "Opcode": op, **d})
                elif task == "PagefaultHard" or op in ("HardFault",) or "HardFault" in op:
                    groups["hardfault"].append({"SystemTime": p["time"], "ProcessId": p["pid"],
                                                "ThreadId": p["tid"], "Opcode": op, **d})
                elif task in ("CSwitch", "ThreadDispatch") or op in ("CSwitch",):
                    groups["cswitch"].append({"SystemTime": p["time"], "ProcessId": p["pid"],
                                              "ThreadId": p["tid"], "Opcode": op, **d})
                elif task == "ReadyThread" or op == "ReadyThread":
                    groups["readythread"].append({"SystemTime": p["time"], "ProcessId": p["pid"],
                                                  "ThreadId": p["tid"], "Opcode": op, **d})
                seen[(task, op)] += 1
            block = None

    # Debug: top (task,opcode) pairs so we know what the decoder labelled them.
    with (OUT / "task_opcode_counts.txt").open("w", encoding="utf-8") as f:
        for (t, o), n in seen.most_common(60):
            f.write(f"{n:9d}  Task={t!r} Opcode={o!r}\n")

    for gname, rows in groups.items():
        if not rows:
            continue
        cols = ["SystemTime", "ProcessId", "ThreadId", "Opcode", "Task"]
        extra = sorted({k for r in rows for k in r if k not in cols})
        cols += extra
        with (OUT / f"{gname}.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        print(f"{gname}: {len(rows)} rows; sample cols={cols}")
    if not groups.get("cswitch"):
        print("NOTE: zero CSwitch events captured (confirmed for this trace).")


if __name__ == "__main__":
    main()

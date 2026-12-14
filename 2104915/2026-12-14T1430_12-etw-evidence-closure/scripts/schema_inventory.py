#!/usr/bin/env python3
"""Enumerate ALL distinct Firefox-provider (TraceLogging) event shapes in a
tracerpt-decoded XML by (Task/Opcode, sorted field names) — a TDH-equivalent
schema inventory, since TraceLogging events are self-describing and tracerpt
decodes them through TDH. Output: schema table + per-shape counts + one full
sample per shape. Args: <trace.csv> <label> <out_dir>"""
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

RX_PID = re.compile(r'ProcessID="(\d+)"')
RX_TID = re.compile(r'ThreadID="(\d+)"')
RX_TIME = re.compile(r'SystemTime="([^"]+)"')
RX_DATA = re.compile(r'<Data Name="([^"]*)"[^>]*>(.*?)</Data>')
RX_TASK = re.compile(r"<Task>([^<]+)</Task>")
RX_OPR = re.compile(r"<RenderingInfo.*?<Opcode>([^<]+)</Opcode>", re.S)


def main() -> None:
    trace, label, out_dir = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    out_dir.mkdir(parents=True, exist_ok=True)
    shapes = Counter()
    samples = {}
    pids_by_shape = {}
    block = None
    with trace.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if block is None:
                if line.lstrip().startswith("<Event"):
                    block = line
                continue
            block += line
            if line.lstrip().startswith("</Event>"):
                if "c923f508-96e4-5515-e32c" in block.lower():
                    tk = RX_TASK.search(block)
                    opr = RX_OPR.search(block)
                    name = (tk.group(1) if tk else "") or (opr.group(1).strip() if opr else "")
                    data = {m.group(1).strip(): m.group(2).strip()
                            for m in RX_DATA.finditer(block)}
                    shape = (name, tuple(sorted(data.keys())))
                    shapes[shape] += 1
                    pm = RX_PID.search(block)
                    if shape not in samples:
                        samples[shape] = {"SystemTime": (RX_TIME.search(block).group(1)
                                                         if RX_TIME.search(block) else ""),
                                          "ProcessId": pm.group(1) if pm else "?", **data}
                        pids_by_shape[shape] = Counter()
                    if pm:
                        pids_by_shape[shape][pm.group(1)] += 1
                block = None
    rows = []
    for shape, n in shapes.most_common():
        rows.append({"label": label, "task": shape[0],
                     "fields": "|".join(shape[1]), "count": n,
                     "pids": ",".join(f"{k}:{v}" for k, v in pids_by_shape[shape].most_common(6))})
    with (out_dir / f"ffx-schema-{label}.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["label", "task", "fields", "count", "pids"])
        w.writeheader()
        w.writerows(rows)
    with (out_dir / f"ffx-samples-{label}.json").open("w", encoding="utf-8", newline="") as f:
        json.dump({"label": label,
                   "shapes": [{"task": s[0], "fields": list(s[1]), "count": shapes[s],
                               "sample": samples[s]} for s in shapes]},
                  f, indent=1, ensure_ascii=False)
    print(f"[{label}] distinct shapes:", len(shapes))
    for shape, n in shapes.most_common(20):
        print(f"  {n:8d}  task={shape[0]!r:30s} fields={shape[1]}")


if __name__ == "__main__":
    main()

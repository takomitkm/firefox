#!/usr/bin/env python3
"""Fast HardFault CSV from cached b1-matched-tx.json (no XML rescan)."""
from __future__ import annotations
import csv
import json
from pathlib import Path

SRC = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/reports/b1-matched-tx.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-repo/2104915/phase-22")
RUNS = {"b1-warm-r1": 10808, "b1-warm-r2": 37608, "b1-warm-r3": 13136}
d = json.loads(SRC.read_text(encoding="utf-8"))

with (OUT / "hardfault-file-correlation.csv").open("w", encoding="utf-8", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["capture", "timestamp_xml", "thread_id", "file_object", "resolved_path",
                "is_font_path", "evidence_level", "read_offset"])
    for tag, tid in RUNS.items():
        rows = d[tag]["hf"]
        for ts, v in rows.items():
            path = v.get("path", "") or ""
            isfont = bool(path and ("windows/fonts" in path.lower() or
                                    path.lower().endswith((".ttf", ".otf", ".ttc"))))
            w.writerow([tag, ts, tid, v.get("fo", ""), path, isfont,
                        "PATH_RESOLVED" if path else "FILEOBJECT_ONLY_NOT_VERIFIED",
                        v.get("off", "")])
        print(tag, "hardfault rows", len(rows))

# FileIO correlation: cached per-TX JSON has no FileIO rows; emit header-only with
# explicit NOT REPARSED marker rather than inventing rows.
with (OUT / "fileio-font-correlation.csv").open("w", encoding="utf-8", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["capture", "status", "note"])
    for tag in RUNS:
        w.writerow([tag, "NOT REPARSED",
                    "FileIO/DiskIO FileObject→FileName join requires decoded XML; 4 ETLs not decoded due to disk limit; B1 XML exists but raw join not re-extracted this phase"])
print("wrote hardfault-file-correlation.csv + fileio-font-correlation.csv")

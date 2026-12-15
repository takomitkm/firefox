#!/usr/bin/env python3
"""Build IPC timeline CSVs from QPC-native join + CSwitch pairing.

No fabricated LoadCmapsRunnable boundaries: without compiled instrumentation,
those columns are NOT VERIFIED.
"""
from __future__ import annotations
import csv
import json
from pathlib import Path

P = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-repo/2104915/phase-22")
SRC = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/reports")
q = json.loads((SRC / "b1-qpc-native.json").read_text(encoding="utf-8"))
freq = 10_000_000

with (P / "ipc-timeline-all.csv").open("w", encoding="utf-8", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["capture", "seq", "message_type", "t2_qpc", "t4_qpc", "t8_qpc",
                "dispatch_ms", "handler_ms", "csw_out_dispatch", "csw_in_dispatch",
                "paired_out_in", "ready_in_dispatch", "hardfault_count",
                "font_hardfault_attributed", "join_status"])
    for tag in ("b1-warm-r1", "b1-warm-r2", "b1-warm-r3"):
        for r in q[tag]["transactions"]:
            w.writerow([tag, r["seq"], r["type"], r["t2_qpc"], r["t4_qpc"], r["t8_qpc"],
                        r["dispatch_ms"], r["handler_ms"], r["validated_csw_out_dispatch"],
                        r["validated_csw_in_dispatch"], r["paired_out_in_count"],
                        r["ready_in_dispatch"], r["hardfault_count"],
                        r["hardfault_font_attributed"], "QPC_VERIFIED_GE_3MS"])

with (P / "loadcmaps-runnable-timeline.csv").open("w", encoding="utf-8", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["capture", "seq", "dispatch_ms", "csw_out_dispatch", "paired_out_in",
                "runnable_start_qpc", "runnable_end_qpc", "runnable_identity",
                "status"])
    for tag in ("b1-warm-r1", "b1-warm-r2", "b1-warm-r3"):
        for r in q[tag]["transactions"]:
            w.writerow([tag, r["seq"], r["dispatch_ms"], r["validated_csw_out_dispatch"],
                        r["paired_out_in_count"], "NOT_AVAILABLE", "NOT_AVAILABLE",
                        "NOT_AVAILABLE", "NOT VERIFIED (no compiled instrumentation)"])

with (P / "font-init-stage-breakdown.csv").open("w", encoding="utf-8", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["capture", "seq", "stage", "duration_ms", "evidence"])
    for tag in ("b1-warm-r1", "b1-warm-r2", "b1-warm-r3"):
        for r in q[tag]["transactions"]:
            w.writerow([tag, r["seq"], "dispatch_T2_to_T4", r["dispatch_ms"], "PROFILER_IPC_MARKERS"])
            w.writerow([tag, r["seq"], "handler_T4_to_T8", r["handler_ms"], "PROFILER_IPC_MARKERS"])
            w.writerow([tag, r["seq"], "CreateFontFace", "", "NOT VERIFIED (no native stack per stage)"])
            w.writerow([tag, r["seq"], "TryGetFontTable", "", "NOT VERIFIED (no native stack per stage)"])
            w.writerow([tag, r["seq"], "ReadCMAP", "", "NOT VERIFIED (no native stack per stage)"])

cross = {
    "note": "Cross-process timeline: profiler IPC markers + QPC join (phase 21), no Unix conversion",
    "runs": {},
    "unavailable": ["LoadCmapsRunnable exact boundaries", "family identity",
                    "per-stage CreateFontFace/TryGetFontTable/ReadCMAP duration",
                    "FontCache service TID", "DirectWrite provider events"],
}
for tag in ("b1-warm-r1", "b1-warm-r2", "b1-warm-r3"):
    cross["runs"][tag] = {
        "profile_start_qpc": q[tag]["profile_start_qpc"], "ptid": q[tag]["ptid"],
        "transactions": [
            {"seq": r["seq"], "t2_qpc": r["t2_qpc"], "t4_qpc": r["t4_qpc"],
             "t8_qpc": r["t8_qpc"], "dispatch_ms": r["dispatch_ms"],
             "handler_ms": r["handler_ms"]} for r in q[tag]["transactions"]],
    }
(P / "parent-content-cross-process-timeline.json").write_text(
    json.dumps(cross, indent=2, ensure_ascii=False), encoding="utf-8")
print("wrote 3 timeline CSVs + cross-process JSON")

#!/usr/bin/env python3
"""Fix anchor-B claims: ProcessStart not present in B1 ETL windows."""
from pathlib import Path

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/reports")
p = WS / "LOADCMAPS-CLOCK-CALIBRATION-CORRECTION.md"
if not p.exists():
    # create from working notes if the full document has not been written yet
    notes = Path("S:/apps/llm/agentwork/.tmp/clock-correction-notes.md").read_text(encoding="utf-8")
    p.write_text(notes, encoding="utf-8")
t = p.read_text(encoding="utf-8")
old = """2. ETW `ProcessStart` for Firefox browser PID 0x9AC4 (39620) header SystemTime
   vs `meta.startTime`: residual -2.08 ms (r1); process-start event precedes
   Firefox's own ProcessStartTime by ~2 ms.
3. ETL session `StartTime` (FILETIME) corresponds to WPR session start ~23:26:00.224
   local; header `TimeCreated` is flush/stop ~23:26:51.224 — 60 s apart is a tracerpt
   offset artifact, not two different clocks."""
new = """2. ETW `ProcessStart` for the Firefox browser PID: **NOT AVAILABLE in the B1 ETLs** —
   a lightweight scan (`b1-anchor-processstart.json`) found no matching ProcessStart row
   for PID 39620/34284/36440; Firefox was created before the WPR session's kernel-process
   events were captured. The earlier -2.08 ms figure came from a different capture and
   must NOT be used here. Consequently only ONE independent anchor (FF-provider QPC vs
   header SystemTime, cross-validated against profile QPC) is available — below the
   required two.
3. ETL session `StartTime` (FILETIME) vs header `TimeCreated`: ~60 s apart, an artifact
   of tracerpt's `+07:59` ISO offset; NOT a second clock and NOT a profiler anchor."""
if old in t:
    t = t.replace(old, new, 1)
else:
    t += "\n\n## Anchor-B correction (B1)\n" + new + "\n"
p.write_text(t, encoding="utf-8")

# main report: fix anchor count statement
q = WS / "LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT.md"
t = q.read_text(encoding="utf-8")
t = t.replace(
    "(profile↔ETW anchor residual 2–7 ms exceeds the 1 ms target for 1–20 ms windows);",
    "(only one independent anchor available, profile↔ETW residual 2–7 ms > 1 ms target);", 1)
t = t.replace(
    "ETW-to-profiler window correlation = **NOT VERIFIED**\n(profile↔ETW anchor residual 2–7 ms exceeds the 1 ms target for 1–20 ms windows);",
    "ETW-to-profiler window correlation = **NOT VERIFIED**\n(only one independent anchor; residual 2–7 ms > 1 ms target for 1–20 ms windows);", 1)
t = t.replace(
    "QPC→FILETIME offset fitted from 87,061 same-event pairs =\n`134414992706654241` ticks (inlier spread ≤0.101 ms); `BootTime` in the ETL header\nis not the QPC epoch. Profile↔ETW anchor residual is +1.99 / +5.21 / +7.22 ms\n(r1/r2/r3), above the 1 ms target → bridge NOT VERIFIED for per-window joins.",
    "QPC→FILETIME offset fitted from 87,061 same-event pairs =\n`134414992706654241` ticks (inlier spread ≤0.101 ms); `BootTime` in the ETL header\nis not the QPC epoch. Profile↔ETW residual is +1.99 / +5.21 / +7.22 ms (r1/r2/r3).\nThe second candidate anchor (ETW ProcessStart for the browser PID) is absent from\nthe B1 ETLs, so the required two independent anchors are NOT available → bridge\nNOT VERIFIED for per-window joins.", 1)
t = t.replace(
    "| ETW↔profiler per-window correlation | NOT VERIFIED | anchor residual 2–7 ms > 1 ms target |",
    "| ETW↔profiler per-window correlation | NOT VERIFIED | 1 anchor only; residual 2–7 ms > 1 ms target |", 1)
q.write_text(t, encoding="utf-8")
print("anchor-B claims corrected in", p.name, "and main report")

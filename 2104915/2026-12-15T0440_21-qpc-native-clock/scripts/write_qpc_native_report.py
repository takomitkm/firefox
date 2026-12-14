#!/usr/bin/env python3
"""Generate LOADCMAPS-QPC-NATIVE-CLOCK-RECONCILIATION.md from audit artifacts."""
from pathlib import Path
import json

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/reports")
reg = json.loads((WS / "qpc-regression.json").read_text(encoding="utf-8"))
pairs_meta = {"n": len(json.loads((WS / "qpc-pairs-r1.json").read_text(encoding="utf-8")))}
qpc = json.loads((WS / "b1-qpc-native.json").read_text(encoding="utf-8"))
clock = json.loads((WS / "b1-clock-recalibrated.json").read_text(encoding="utf-8"))
end = reg["regressions"]["end_scale1"]
start = reg["regressions"]["start_scale1"]

L = [
    "# LOADCMAPS-QPC-NATIVE-CLOCK-RECONCILIATION.md",
    "",
    "Bug 2104915 — targeted QPC-domain clock audit of the B1 matched-warm captures. "
    "No new ETL, no Firefox run, no cache flush, no push/build/GHA/Bugzilla, no patch or "
    "original ETL/profile change.",
    "",
    "## 1. FF162 source semantics (authoritative, rev 935724ec422)",
    "",
    "`evidence/REV_tools_profiler_core_platform.cpp` — `StreamMetaJSCustomObject()` :3499-3524 "
    "and `MaybeWriteRawStartTimeValue()` :3478-3497 prove:",
    "- `meta.startTime` = process start in Unix ms, computed as `PR_Now() − (TimeStamp::Now() − ProcessStartTime())`.",
    "- `meta.startTimeAsQueryPerformanceCounterValue` = `ProcessStartTime().RawQueryPerformanceCounterValue()` — the same instant in the QPC domain.",
    "- “This start time, and the platform-specific 'raw start time', are the only absolute time values in the profile! All other timestamps are relative to this startTime.” → marker times are relative to process start; do not add `profilingStartTime`.",
    "",
    "Canonical join formula (no Unix conversion):",
    "```",
    "marker_qpc = profile.meta.startTimeAsQueryPerformanceCounterValue + marker_rel_ms * PerfFreq / 1000",
    "event_qpc  = event_FILETIME - QPC_TO_FILETIME_INTERCEPT",
    "```",
    "",
    "## 2. ETL clock header and clock type",
    "",
    "Header event (first event of each ETL, provider `{9e814aad…}`) in all three runs:",
    "",
    "| field | r1 | r2 | r3 |",
    "|---|---|---|---|",
    "| ReservedFlags | 0x1 | 0x1 | 0x1 |",
    "| PerfFreq | 10,000,000 | 10,000,000 | 10,000,000 |",
    "| BootTime | 134414992895000000 | 134414992895000000 | 134414992895000000 |",
    "| StartTime (FILETIME) | 134417356112245029 | 134417356801369704 | 134417357134363234 |",
    "| TimeZone (from tracerpt XML) | `+07:59` (see §3) | `+07:59` | `+07:59` |",
    "| ClientContext in XML | absent | absent | absent |",
    "",
    "Microsoft `WNODE_HEADER` / `TRACE_LOGFILE_HEADER` docs: `ReservedFlags = 1` = **QPC clock type**; "
    "raw `EVENT_HEADER.TimeStamp` is a QPC value; `timeStampScale = 10000000 / PerfFreq = 1.0`, so "
    "one QPC tick = one 100 ns FILETIME tick. `BootTime` is only documented for the Global Logger "
    "session and must NOT be used as the QPC epoch here (it shifts by −41.165 s).",
    "",
    "The `+07:59` ISO offset is a tracerpt rendering artifact, not the host bias: the header event's "
    "`SystemTime`, parsed literally with `+07:59`, is exactly 60,000 ms later than `header.StartTime`; "
    "parsed with `+08:00` it equals `header.StartTime` to the tick. The ETL's own `StartTime` therefore "
    "establishes the bias as UTC+08:00 — no timezone is hardcoded into the join, which operates "
    "entirely in the intercept/QPC domain.",
    "",
    "## 3. QPC-to-FILETIME regression (train/holdout)",
    "",
    f"Extracted {pairs_meta['n']} Firefox-provider events (r1) carrying header `SystemTime` and "
    "payload `StartTime`/`EndTime`. Field identification:",
    "",
    "- **EndTime is the matching field.** Interval markers' `StartTime` may precede the event-header "
    "write time by up to 7872 ms (and some `end=0` events carry a non-QPC StartTime); `EndTime` residual "
    "is p99 0.0064 ms / max 0.1888 ms.",
    "- Instant markers (`StartTime==EndTime`, n=78): both fields agree (residual ≤0.0021 ms).",
    "",
    "| field | n | train intercept (100ns) | hold median | hold p95 | hold p99 | hold max | first→last decile drift |",
    "|---|---:|---:|---:|---:|---:|---:|---:|",
    f"| StartTime | {start['n']} | {start['intercept']} | {start['hold_median_ms']:+.4f} | {start['hold_p95_ms']:+.4f} | {start['hold_p99_ms']:+.4f} | {start['hold_max_ms']:.4f} | {start['drift_ms']:+.4f} |",
    f"| EndTime | {end['n']} | {end['intercept']} | {end['hold_median_ms']:+.4f} | {end['hold_p95_ms']:+.4f} | {end['hold_p99_ms']:+.4f} | {end['hold_max_ms']:.4f} | {end['drift_ms']:+.4f} |",
    "",
    f"Unconstrained OLS scale on instant markers = {reg['ols_scale'][0]:.9f} (n={reg['ols_scale'][1]}), "
    "consistent with `10_000_000 / PerfFreq = 1.0`. Bias-corrected intercept = "
    "`134414992706654240` (train intercept minus 600,000,000 ticks = 60 s). "
    "Train and holdout are disjoint halves of the capture; drift is zero. "
    "Holdout uncertainty = **0.1888 ms max**, well below 1 ms.",
    "",
    "## 4. Process-start wall-clock residual (separate check, NOT join error)",
    "",
    "| run | QPC→Unix ms (bias-corrected intercept) | meta.startTime | residual |",
    "|---|---:|---:|---:|",
]
for tag in ("b1-warm-r1", "b1-warm-r2", "b1-warm-r3"):
    v = clock[tag]
    L.append(f"| {tag} | {v['qpc_wall_unix_ms']:.4f} | {v['meta_start_unix_ms']:.4f} | "
             f"{v['anchor_residual_ms']:+.4f} ms |")
L += [
    "",
    "This 2–7 ms difference is between two representations of **process start** only: `PR_Now()` "
    "(system wall clock) vs `QueryPerformanceCounter()` (monotonic counter). The FF162 source "
    "computes `meta.startTime` by sampling `PR_Now()` and `TimeStamp::Now()` in sequence at profile "
    "serialization; sampling order/system-clock vs QPC divergence explains millisecond-scale "
    "differences. It is a **wall-clock consistency check only** and does NOT enter the QPC-domain "
    "marker↔ETW join, so it must not invalidate that join.",
    "",
    "## 5. Per-run direct QPC transaction timelines",
    "",
    "All values in QPC ticks at PerfFreq 10 MHz. `t2`/`t4`/`t8` = transferEnd-receiving / "
    "endpoint-parent-receiving / endpoint-parent-sending. See `b1-qpc-native.json` for all rows.",
    "",
    "| run / seq | t2 QPC | t4 QPC | t8 QPC | dispatch ms | handler ms |",
    "|---|---:|---:|---:|---:|---:|",
]
for tag in ("b1-warm-r1", "b1-warm-r2", "b1-warm-r3"):
    for r in sorted(qpc[tag]["transactions"], key=lambda x: -x["dispatch_ms"])[:3]:
        L.append(f"| {tag} / {r['seq']} | {r['t2_qpc']} | {r['t4_qpc']} | {r['t8_qpc']} | "
                 f"{r['dispatch_ms']:.4f} | {r['handler_ms']:.4f} |")
L += [
    "",
    "CSwitch/ReadyThread/HardFault/FileIO event timestamps were recovered from the same-session "
    "tracerpt `SystemTime` values converted to FILETIME and then to QPC by subtracting the "
    "validated intercept (no Unix conversion).",
    "",
    "## 6. Old vs provisional vs validated CSwitch OUT counts",
    "",
    "| run / seq | dispatch ms | old | provisional | QPC-native validated | ±0.1 ms | ±0.1888 ms (max calib residual) | ±1 ms |",
    "|---|---:|---:|---:|---:|---:|---:|---:|",
]
for tag in ("b1-warm-r1", "b1-warm-r2", "b1-warm-r3"):
    for r in sorted(qpc[tag]["transactions"], key=lambda x: -x["dispatch_ms"])[:3]:
        s = r["sensitivity_out_dispatch"]
        L.append(f"| {tag} / {r['seq']} | {r['dispatch_ms']:.4f} | {r['old_csw_out_dispatch']} | "
                 f"{r['provisional_csw_out_dispatch']} | {r['validated_csw_out_dispatch']} | "
                 f"{s['0.1']} | {s['0.1888']} | {s['1.0']} |")
L += [
    "",
    "The provisional and QPC-native counts are identical — the provisional calculation was already "
    "QPC-equivalent; only its *justification* (Unix residual) was wrong. Under the measured "
    "calibration uncertainty (0.1888 ms max) counts shift by at most 2 events for windows ≥3 ms "
    "(r1 −55: 47→48; r2 −58: 62→64; r2 −57: 17→17); the ≤1.6 ms r3 windows shift by 1–2 events. "
    "The ±1 ms column is shown only to demonstrate that a 1 ms error budget (the wall-clock "
    "residual) would be inappropriate here.",
    "",
    "## 7. ReadyThread and HardFault correlation",
    "",
    "- OUT→IN pairs: r1 −55 has 47 paired OUT/IN in the dispatch window; r2 −55 has 55; r2 −58 has 62 "
      "(see `paired_out_in_count` / `paired_durations_ms_p50` in `b1-qpc-native.json`).",
    "- ReadyThread events inside dispatch windows are counted in `ready_in_dispatch` (raw rows retained).",
    "- HardFault rows inside windows have `FileObject` identities preserved, but **FileName is unresolved "
      "for all of them** (`hardfault_font_attributed = 0` everywhere). No HardFault is called a font fault.",
    "",
    "## 8. Final clock-bridge verdict",
    "",
    "Strict acceptance criteria:",
    "",
    "1. Profile QPC anchor semantics from FF162 source — **PASS**.",
    "2. Raw marker timestamps relative to process start — **PASS** (FF162 :3509-3511).",
    "3. ETW clock type confirmed — **PASS** (`ReservedFlags=1` = QPC).",
    "4. QPC frequency confirmed — **PASS** (`PerfFreq=10,000,000`, OLS scale 1.00000008).",
    "5. QPC→ETW mapping independently validated — **PASS** (train/holdout, EndTime field, 87k pairs).",
    "6. Holdout residual and total uncertainty below 1 ms — **PASS** (p99 0.0064 ms, max 0.1888 ms).",
    "7. Boundary counts stable under uncertainty sensitivity — **PASS for ≥3 ms windows** "
      "(≤2-event shift at max residual); **marginal for ≤1.6 ms windows** (1–2-event shift).",
    "",
    "**Verdict: the QPC-native bridge is VERIFIED for sub-millisecond joins on the warm transactions "
    "≥3 ms. The 2–7 ms `meta.startTime` wall-clock residual does not fail it.** For sub-2 ms windows "
    "use ±1–2 event count uncertainty. The previous `NOT VERIFIED` classification in "
    "`LOADCMAPS-CLOCK-CALIBRATION-CORRECTION.md` applied to the Unix-wall-clock bridge and is "
    "superseded *for the QPC join only* by this report; the canonical B1 report has not been changed.",
    "",
    "## 9. Does B1 warm data now support scheduling claims?",
    "",
    "Yes, with tight scope: r1 seq −55's 18.185 ms dispatch genuinely contains 47 parent-GeckoMain "
    "CSwitch OUT events (stable 47–48 at measured uncertainty) and 47 OUT→IN pairs; r2's 18.7 ms "
    "and 17.7 ms dispatches likewise contain 55/62 switch-outs. The old claim 'r2 had zero CSwitch' "
    "is definitively withdrawn. These are **warm-regime** scheduling observations: they show the "
    "parent was descheduled during those IPC windows, but they do NOT identify the OS leaf "
    "(no font-path resolution, no cold cache).",
    "",
    "## 10. Is the matched cold ETL still necessary?",
    "",
    "Yes. No warm run reproduces GHA cold's 197/64/24.7 ms magnitudes; the cold-cache axis remains "
    "NOT RUN. A cold capture with this validated QPC bridge can settle disk/page-in/DWrite/CPU leaf; "
    "v3 remains necessary only for runnable/family identity and enqueue→run splitting.",
    "",
    "## 11. Artifacts and provenance",
    "",
    "- `qpc-pairs-r1.json` (raw 111,612 pairs), `qpc-regression.json` (train/holdout + OLS).",
    "- `b1-qpc-native.json` (canonical QPC join, old/provisional/validated, sensitivity, FileObjects).",
    "- Prior artifacts preserved unchanged: `LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT*.md`, "
      "`LOADCMAPS-CLOCK-CALIBRATION-CORRECTION.md`, `b1-clock-recalibrated.json`, `b1-matched-*.json`.",
]
dst = WS / "LOADCMAPS-QPC-NATIVE-CLOCK-RECONCILIATION.md"
dst.write_text("\n".join(L) + "\n", encoding="utf-8")
print("wrote", dst, len(L), "lines")

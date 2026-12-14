#!/usr/bin/env python3
"""Write the final full clock-calibration correction report."""
from pathlib import Path
import json

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/reports")
R = WS.parent / "reports"
rec = json.loads((WS / "b1-clock-recalibrated.json").read_text(encoding="utf-8"))
audit = json.loads((WS / "b1-clock-bridge-audit.json").read_text(encoding="utf-8"))
ETW = WS.parent / "etl"
meta_by_tag = {}
for tag in ("b1-warm-r1", "b1-warm-r2", "b1-warm-r3"):
    m = json.loads((ETW / f"profile-{tag}.json").read_text(encoding="utf-8"))["meta"]
    meta_by_tag[tag] = m


def txrow(tag, seq):
    return next((r for r in rec[tag]["transactions"] if r["seq"] == seq), None)


L = [
    "# LOADCMAPS-CLOCK-CALIBRATION-CORRECTION.md",
    "",
    "Bug 2104915 — targeted correction of the **B1 matched-warm** capture report. "
    "No new capture, no cache flush, no push, no build, no GHA, no Bugzilla, no patch change.",
    "",
    "## 1. Verdict",
    "",
    "- The previous profiler→ETW bridge (`delta = first_etw_event_absolute − meta.startTime`) "
    "is **invalid**. The first ETW event is not a sync anchor; tracerpt emits `+07:59` while "
    "the host is UTC+08:00, introducing a spurious +60 s in the literal reading.",
    "- FF162's exact implementation (below) says marker times are relative to **process start**, "
    "and `profilingStartTime` must not be added again. The old script did neither.",
    "- Only **one** independent anchor is available in these ETLs (Firefox-provider QPC payload "
    "vs header SystemTime, cross-checked with `meta.startTimeAsQueryPerformanceCounterValue`). "
    "The ProcessStart anchor is absent. Profile↔ETW residual is 2–7 ms, above the 1 ms target.",
    "- Therefore: warm profiler transaction timings = OBSERVED; ETW CSwitch identity = PROVEN; "
    "**ETW↔profiler window correlation = NOT VERIFIED**; OS events inside individual IPC "
    "windows = NOT VERIFIED. The old 26/0/zero counts are withdrawn, not silently replaced.",
    "",
    "## 2. FF162 exact source (authoritative; rev 935724ec422)",
    "",
    "`evidence/REV_tools_profiler_core_platform.cpp`:",
    "- `:3478-3497` `MaybeWriteRawStartTimeValue()` — on Windows writes "
    "`startTimeAsQueryPerformanceCounterValue` = `aStartTime.RawQueryPerformanceCounterValue()` "
    "with `aStartTime = CorePS::ProcessStartTime()`.",
    "- `:3506-3511` comment: “This start time, and the platform-specific 'raw start time', are "
    "the only absolute time values in the profile! All other timestamps are relative to this startTime.” "
    "`meta.startTime` = Unix ms of process start, computed via `PR_Now() − (now − ProcessStartTime)`.",
    "- `:3522-3524` `profilingStartTime` = `ProfilingStartTime − ProcessStartTime` (ms); "
    "markers already include it. Adding it again is wrong.",
    "",
    "## 3. Metadata extracted from the three profiles",
    "",
    "| run | startTime (Unix ms) | profilingStartTime (ms) | profilingEndTime (ms) | startTimeAsQPC | raw marker origin |",
    "|---|---:|---:|---:|---:|---|",
]
for tag in ("b1-warm-r1", "b1-warm-r2", "b1-warm-r3"):
    m = meta_by_tag[tag]
    L.append(f"| {tag} | {m['startTime']:.4f} | {m['profilingStartTime']:.4f} | "
             f"{m['profilingEndTime']:.4f} | {int(m['startTimeAsQueryPerformanceCounterValue'])} | "
             "process start (FF162 :3509-3511) |")
L += [
    "",
    "## 4. ETL header and QPC bridge",
    "",
    "- ETL header (`EventID 0`, provider `{9e814aad…}`) in all three runs: `PerfFreq = 10,000,000` "
    "(1 tick = 100 ns), `BootTime = 134414992895000000`, `StartTime` ≈ session start, "
    "`TimeCreated` ≈ session close (60 s later in literal `+07:59` reading).",
    "- `BootTime` is **not** the QPC epoch: using `BootTime + qpc` shifts by −41.165 s. Do not use it.",
    "- 87,061 Firefox-provider events per run carry both header `SystemTime` (100 ns FILETIME) and "
    "payload `StartTime`/`EndTime` (QPC ticks). Re-reading tracerpt ISO as `+08:00`, median "
    "QPC→FILETIME offset = `134414992706654241` ticks; inlier spread ≤0.101 ms (100 ns ISO rounding).",
    "- Marker wall time = `meta.startTime + marker_rel_ms`. ETW event wall time = "
    "`(OFFSET + qpc_ticks)/10000 − 11644473600000`. Do not use the first ETW event as an anchor.",
    "",
    "## 5. Anchors and residuals",
    "",
    "| anchor | r1 | r2 | r3 | usable? |",
    "|---|---:|---:|---:|---|",
]
r1, r2, r3 = (rec[t] for t in ("b1-warm-r1", "b1-warm-r2", "b1-warm-r3"))
L += [
    f"| QPC+OFFSET vs meta.startTime | {r1['anchor_residual_ms']:+.3f} ms | "
    f"{r2['anchor_residual_ms']:+.3f} ms | {r3['anchor_residual_ms']:+.3f} ms | "
    "one anchor; residual from PR_Now() sampling |",
    "| ETW ProcessStart of browser PID vs meta.startTime | absent | absent | absent | "
    "NOT AVAILABLE in B1 ETLs (`b1-anchor-processstart.json`) |",
    "| ETL header StartTime vs TimeCreated | 60 s apart | 60 s apart | 60 s apart | "
    "tracerpt `+07:59` artifact; not a profiler anchor |",
    "",
    "**Acceptable bound defined before the join:** sub-millisecond (≤1 ms) for 1–20 ms warm "
    "transactions. Achieved inside the ETW session (0.1 ms), but not across profiler↔ETW "
    "(2–7 ms). Bridge = **NOT VERIFIED**; only one independent anchor available.",
    "",
    "## 6. Old vs corrected per-window counts (both retained)",
    "",
    "| run / seq | dispatch (ms) | old CSwitch OUT | corrected CSwitch OUT | old font HF | corrected HF (path unresolved) |",
    "|---|---:|---:|---:|---:|---:|",
]
for tag in ("b1-warm-r1", "b1-warm-r2", "b1-warm-r3"):
    for seq in (-55, -57, -58):
        r = txrow(tag, seq)
        if r:
            L.append(f"| {tag} / {seq} | {r['dispatch_ms']:.4f} | {r['old_csw_out_dispatch']} | "
                     f"{r['new_csw_out_dispatch']} | {r['old_font_hardfaults']} | "
                     f"{r['new_hardfaults_in_window']} |")
L += [
    "",
    "The corrected counts come from `b1-clock-recalibrated.json` (two independent "
    "implementations — a full XML scan and a cached-array replay — produced identical "
    "numbers). They are **diagnostic only**: the >1 ms bridge uncertainty forbids using "
    "them as causal evidence. All HardFault rows have `FileObject` but no resolved "
    "`FileName`; font attribution remains NOT VERIFIED.",
    "",
    "## 7. Parity reconciliation",
    "",
    "- PROVEN: Firefox xul.dll breakpadId, fixture bytes (sha256), startup args, effective "
    "profiler features, no-BiDi harness, OS build number 26300.",
    "- NOT PROVEN / DIFFERENT: runner hardware (GHA `windows-latest` VM vs local host), "
    "installed-font set, DirectWrite/font-cache state, OS cache state (warm local; cold NOT RUN).",
    "- GHA `/r/static/array.js` 404 is **PROVEN** by the server access log "
    "(run 49125630223, `0_cold-font (live).txt` lines 162/168/174). The local B1 404 is "
    "code-level inference only — no local HTTP access log was captured.",
    "",
    "## 8. Data provenance",
    "",
    "- `LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT-ORIGINAL.md` — verbatim pre-correction report.",
    "- `b1-clock-bridge-audit.json`, `b1-clock-recalibrated.json`, `b1-anchor-processstart.json` "
    "— new audit/recalculation data (original `b1-matched-*.json` untouched).",
    "- `b1-clock-bridge-audit.json` was produced before the `+07:59`→`+08:00` fix; its "
    "QPC-as-FILETIME intermediate residuals are documented as superseded by §4 above.",
]
(WS / "LOADCMAPS-CLOCK-CALIBRATION-CORRECTION.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("wrote correction report", len(L), "lines")

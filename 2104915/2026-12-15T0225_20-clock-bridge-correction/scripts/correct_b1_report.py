#!/usr/bin/env python3
"""Produce corrected report: preserve original, write corrected version."""
from pathlib import Path
import shutil

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/reports")
orig = WS / "LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT.md"
bak = WS / "LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT-ORIGINAL.md"
if not bak.exists():
    shutil.copy2(orig, bak)

REPLACEMENTS = [
    # 1. Prominent clock-correction banner after the title block
    ("**Honest headline:**", """## ⚠ CLOCK-CALIBRATION CORRECTION (supersedes §5 and all per-window ETW counts in §6–§8)

**The previous profiler→ETW time bridge was invalid.** It used
`delta = first_etw_event_absolute - meta.startTime`; the first ETW event is an arbitrary
buffer-flush event, not a synchronization anchor, and tracerpt's ISO `+07:59` offset was
interpreted literally against the host's real UTC+08:00 timezone (spurious +60 s).
The old per-window CSwitch/HardFault counts in `b1-matched-windowed.json` are
**NOT VERIFIED** and are preserved only for provenance. Warm profiler transaction
timings (dispatch/handler) are unaffected — they are computed entirely inside the
profiler timeline. See the new `b1-clock-recalibrated.json` (old vs corrected values),
`b1-clock-bridge-audit.json`, and `LOADCMAPS-CLOCK-CALIBRATION-CORRECTION.md`.

**Corrected classification:** warm profiler transaction timings = OBSERVED; ETW CSwitch
identity/decoder = PROVEN; ETW-to-profiler window correlation = **NOT VERIFIED**
(profile↔ETW anchor residual 2–7 ms exceeds the 1 ms target for 1–20 ms windows);
OS events inside individual IPC windows = **NOT VERIFIED** (FileObject→FileName
unresolved for all parent HardFault rows in these captures).

---

**Honest headline:**"""),
    # 2. §3 fine-grained data mention new files
    ("Fine-grained data:\n`reports/b1-matched-final.json`, `reports/b1-matched-windowed.json`.",
     """Fine-grained data:
`reports/b1-matched-final.json`, `reports/b1-matched-windowed.json` (old window counts,
superseded), `reports/b1-clock-recalibrated.json` (corrected old-vs-new)."""),
    # 3. §5 replace old clock calibration claim
    ("## 5. Same-run clock calibration", """## 5. Same-run clock calibration — SUPERSEDED, see correction banner and companion correction report

The previous anchor (`first ETW event − meta.startTime`) is invalid. FF162
`tools/profiler/core/platform.cpp:3478-3524` proves `meta.startTime` and
`startTimeAsQueryPerformanceCounterValue` describe the **same** `ProcessStartTime`,
and all marker times are already relative to process start (do **not** add
`profilingStartTime`). QPC→FILETIME offset fitted from 87,061 same-event pairs =
`134414992706654241` ticks (inlier spread ≤0.101 ms); `BootTime` in the ETL header
is not the QPC epoch. Profile↔ETW anchor residual is +1.99 / +5.21 / +7.22 ms
(r1/r2/r3), above the 1 ms target → bridge NOT VERIFIED for per-window joins."""),
    # 4. §6 old numbers must be marked provisional
    ("| r1 / -55 | **18.185 ms** | 3.619 ms | **26** (raw reasons incl. 0/5/27/32 — generic) | 0 |",
     "| r1 / -55 | **18.185 ms** | 3.619 ms | **26 old / 47 corrected** (NOT VERIFIED) | 0 old / 19 corrected (FileObject, path unresolved — font attribution NOT VERIFIED) |"),
    ("| r2 / -55 | **18.744 ms** | 0.043 ms | 0 | 0 |",
     "| r2 / -55 | **18.744 ms** | 0.043 ms | **0 old / 55 corrected** (NOT VERIFIED) | 0 old / 24 corrected (path unresolved) |"),
    ("- The **≈18 ms dispatch waits** in r1/r2 are **OBSERVED**, with r1's 26 parent-GM CSwitch\n  OUT events showing the parent was descheduled during that window; r2's 18.7 ms window\n  shows **no** parent-GM CSwitch — so even within warm runs the mechanism varies\n  (scheduling vs in-thread work), and neither establishes the GHA 197 ms leaf.",
     "- The **≈18 ms dispatch waits** in r1/r2 are **OBSERVED** (profiler timeline). The\n  claim that r1's window had 26 and r2's had zero CSwitch OUT is **withdrawn**:\n  after QPC recalibration both windows contain parent-GM switch-outs (47 / 55),\n  but the bridge residual (2–7 ms) exceeds the 1 ms target, so these per-window\n  ETW counts remain **NOT VERIFIED** and must not be used as causal evidence."),
    ("- **No font-data HardFault** falls in any transaction window in these warm runs.",
     "- **No font-attributed HardFault** is proven in any transaction window: the old\n  zero count came from filtering on resolved paths; after recalibration 19/24\n  FileObject-bearing HardFault rows fall in r1/r2 windows, but FileRundown→FileName\n  is unresolved for all of them, so font attribution stays NOT VERIFIED."),
    # 5. §8 HardFault note
    ("- Parent-GM HardFault rows with FileObject exist across each run (r1 562, r2 487, r3 432\n  file-mapped faults) but **none land inside the IPC windows** in these warm captures.",
     "- Parent-GM HardFault rows with FileObject exist across each run (r1 562, r2 487, r3 432);\n  after QPC recalibration some land inside IPC windows, but **none have a resolved\n  FileName**, so no font-file mapping is proven (old 'none land inside' claim withdrawn)."),
    # 6. evidence matrix entries
    ("| Parent GM was descheduled during r1's 18.2 ms dispatch | OBSERVED (26 CSwitch OUT) | windowed CSwitch count |",
     "| Parent GM was descheduled during r1's 18.2 ms dispatch | NOT VERIFIED (old 26 → corrected 47, bridge >1 ms) | clock-recalibrated.json |"),
    ("| GHA cold TX3/TX4 HOL is caused by `LoadCmapsRunnable` | SUPPORTED (session-09, different capture) — **not verified by this capture** | 96.2% samples across 9 captures |",
     "| GHA cold TX3/TX4 HOL is caused by `LoadCmapsRunnable` | SUPPORTED (session-09, different capture) — **not verified by this capture** | 96.2% samples across 9 captures |\n| ETW↔profiler per-window correlation | NOT VERIFIED | anchor residual 2–7 ms > 1 ms target |\n| `array.js` 404 in original GHA capture | PROVEN | GHA server access log, run 49125630223 lines 162/168/174 (local 404 = code-level inference only) |"),
    # 7. Append decisions section before end
    ("- **Remote-tip note (read-only observation):**", """## 13. Decision after clock reanalysis

1. **Are the three warm captures useful as a baseline?** Yes — as warm-regime profiler
   transaction timings only (≤18.7 ms dispatch / ≤10.7 ms handler). They are NOT a GHA
   cold reproduction and NOT an OS-leaf baseline.
2. **Do the same-run CSwitch correlations survive correct QPC alignment?** No. The
   original 26/0/zero counts were an artifact of an invalid bridge; corrected counts
   (47/55/62) exceed the uncertainty bound, so the per-window correlation is NOT VERIFIED.
3. **Is any existing warm run sufficient to explain the GHA cold delay?** No. No warm run
   reproduces 197/64/24.7 ms; the cold-cache axis is NOT RUN.
4. **Does another cold capture remain necessary?** Yes, for the OS leaf — but only with
   a validated QPC bridge (BootTime not used; +08:00 ISO interpretation; two anchors)
   and a cache-cold VM. For family identity, v3 is needed instead.
5. **Does the remaining uncertainty require v3?** For OS leaf: no (a corrected cold
   stock ETW capture suffices). For runnable/family identity and enqueue→run split: yes.

## 14. Clock-correction provenance
- `LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT-ORIGINAL.md` — verbatim pre-correction report.
- `LOADCMAPS-CLOCK-CALIBRATION-CORRECTION.md` — full FF162 source audit, anchors, residuals.
- `b1-clock-bridge-audit.json`, `b1-clock-recalibrated.json`, `b1-anchor-processstart.json` — data.
- Old `b1-matched-final.json`/`b1-matched-windowed.json` preserved unchanged.

- **Remote-tip note (read-only observation):**"""),
]

text = orig.read_text(encoding="utf-8")
for old, new in REPLACEMENTS:
    if old not in text:
        raise SystemExit("MISSING ANCHOR: " + old[:80])
    text = text.replace(old, new, 1)
orig.write_text(text, encoding="utf-8")
print("report corrected; original preserved at", bak.name)

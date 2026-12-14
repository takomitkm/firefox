# 2026-12-15T0225_20-clock-bridge-correction

Bug 2104915 — targeted correction of the B1 matched-warm report's profiler→ETW
time bridge. No new capture / cache flush / push / build / GHA / Bugzilla / patch
change; original ETLs, profiler JSONs and prior b1-matched-*.json untouched.

## Verdict
- Old bridge `delta = first_etw_event − meta.startTime` is INVALID: first ETW event
  is not a sync anchor, and tracerpt's `+07:59` ISO offset vs host UTC+08:00 adds
  a spurious +60 s. All per-window ETW counts in the old report are superseded.
- FF162 exact source (`REV_tools_profiler_core_platform.cpp:3478-3524`, pinned
  935724ec422): `meta.startTime` and `startTimeAsQueryPerformanceCounterValue`
  are the SAME process start; all marker times are relative to process start;
  never add `profilingStartTime` again.
- Valid QPC→FILETIME offset fitted from 87,061 same-event pairs (FF provider
  header SystemTime vs payload QPC), ISO read as +08:00:
  `134414992706654241` ticks, inlier spread <=0.101 ms. `BootTime` in the ETL
  header is NOT the QPC epoch (using it shifts -41.165 s).
- Only ONE independent anchor available (ETW ProcessStart of browser PID absent
  in all three B1 ETLs). Profile↔ETW residual +1.99 / +5.21 / +7.22 ms > 1 ms
  target → bridge **NOT VERIFIED** for per-window joins.

## Corrected classification
Warm profiler transaction timings = OBSERVED; ETW CSwitch identity = PROVEN;
ETW↔profiler window correlation = NOT VERIFIED; OS events inside individual IPC
windows = NOT VERIFIED. Old counts (26/0/0) withdrawn, corrected (47/55/62)
retained as diagnostic only. All HardFaults have FileObject but unresolved
FileName → font attribution NOT VERIFIED.

## Parity / array.js
GHA `/r/static/array.js` 404 now PROVEN via GHA server access log
(run 49125630223, `evidence/gha-array-js-404-evidence.txt`, lines 162/168/174).
Local 404 remains code-level inference only (no local HTTP access log).
Runner hardware, installed fonts, DirectWrite/font-cache state NOT PROVEN equal;
OS cache state NOT RUN.

## Files
- `reports/LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT.md` — corrected 12-section report
  + clock-correction banner + §13 decisions + §14 provenance.
- `reports/LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT-ORIGINAL.md` — verbatim pre-correction.
- `reports/LOADCMAPS-CLOCK-CALIBRATION-CORRECTION.md` — full audit (FF162 source,
  anchors, residuals, old-vs-new table, parity, provenance).
- `reports/b1-clock-recalibrated.json`, `b1-clock-bridge-audit.json`,
  `b1-anchor-processstart.json` — new audit/recalculation data.
- `scripts/` — read-only audit/recalibration/report-correction scripts (9 files).
- `evidence/gha-array-js-404-evidence.txt` — extracted 404 lines from GHA log.

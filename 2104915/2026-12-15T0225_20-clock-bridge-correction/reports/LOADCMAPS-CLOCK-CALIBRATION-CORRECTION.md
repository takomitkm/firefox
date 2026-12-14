# LOADCMAPS-CLOCK-CALIBRATION-CORRECTION.md

Bug 2104915 — targeted correction of the **B1 matched-warm** capture report. No new capture, no cache flush, no push, no build, no GHA, no Bugzilla, no patch change.

## 1. Verdict

- The previous profiler→ETW bridge (`delta = first_etw_event_absolute − meta.startTime`) is **invalid**. The first ETW event is not a sync anchor; tracerpt emits `+07:59` while the host is UTC+08:00, introducing a spurious +60 s in the literal reading.
- FF162's exact implementation (below) says marker times are relative to **process start**, and `profilingStartTime` must not be added again. The old script did neither.
- Only **one** independent anchor is available in these ETLs (Firefox-provider QPC payload vs header SystemTime, cross-checked with `meta.startTimeAsQueryPerformanceCounterValue`). The ProcessStart anchor is absent. Profile↔ETW residual is 2–7 ms, above the 1 ms target.
- Therefore: warm profiler transaction timings = OBSERVED; ETW CSwitch identity = PROVEN; **ETW↔profiler window correlation = NOT VERIFIED**; OS events inside individual IPC windows = NOT VERIFIED. The old 26/0/zero counts are withdrawn, not silently replaced.

## 2. FF162 exact source (authoritative; rev 935724ec422)

`evidence/REV_tools_profiler_core_platform.cpp`:
- `:3478-3497` `MaybeWriteRawStartTimeValue()` — on Windows writes `startTimeAsQueryPerformanceCounterValue` = `aStartTime.RawQueryPerformanceCounterValue()` with `aStartTime = CorePS::ProcessStartTime()`.
- `:3506-3511` comment: “This start time, and the platform-specific 'raw start time', are the only absolute time values in the profile! All other timestamps are relative to this startTime.” `meta.startTime` = Unix ms of process start, computed via `PR_Now() − (now − ProcessStartTime)`.
- `:3522-3524` `profilingStartTime` = `ProfilingStartTime − ProcessStartTime` (ms); markers already include it. Adding it again is wrong.

## 3. Metadata extracted from the three profiles

| run | startTime (Unix ms) | profilingStartTime (ms) | profilingEndTime (ms) | startTimeAsQPC | raw marker origin |
|---|---:|---:|---:|---:|---|
| b1-warm-r1 | 1797262011846.8406 | 25.0511 | 10197.1663 | 2363411834048 | process start (FF162 :3509-3511) |
| b1-warm-r2 | 1797262080807.1455 | 26.9112 | 11538.8625 | 2364101469293 | process start (FF162 :3509-3511) |
| b1-warm-r3 | 1797262114029.0864 | 26.5896 | 10529.9219 | 2364433708825 | process start (FF162 :3509-3511) |

## 4. ETL header and QPC bridge

- ETL header (`EventID 0`, provider `{9e814aad…}`) in all three runs: `PerfFreq = 10,000,000` (1 tick = 100 ns), `BootTime = 134414992895000000`, `StartTime` ≈ session start, `TimeCreated` ≈ session close (60 s later in literal `+07:59` reading).
- `BootTime` is **not** the QPC epoch: using `BootTime + qpc` shifts by −41.165 s. Do not use it.
- 87,061 Firefox-provider events per run carry both header `SystemTime` (100 ns FILETIME) and payload `StartTime`/`EndTime` (QPC ticks). Re-reading tracerpt ISO as `+08:00`, median QPC→FILETIME offset = `134414992706654241` ticks; inlier spread ≤0.101 ms (100 ns ISO rounding).
- Marker wall time = `meta.startTime + marker_rel_ms`. ETW event wall time = `(OFFSET + qpc_ticks)/10000 − 11644473600000`. Do not use the first ETW event as an anchor.

## 5. Anchors and residuals

| anchor | r1 | r2 | r3 | usable? |
|---|---:|---:|---:|---|
| QPC+OFFSET vs meta.startTime | +1.988 ms | +5.208 ms | +7.220 ms | one anchor; residual from PR_Now() sampling |
| ETW ProcessStart of browser PID vs meta.startTime | absent | absent | absent | NOT AVAILABLE in B1 ETLs (`b1-anchor-processstart.json`) |
| ETL header StartTime vs TimeCreated | 60 s apart | 60 s apart | 60 s apart | tracerpt `+07:59` artifact; not a profiler anchor |

**Acceptable bound defined before the join:** sub-millisecond (≤1 ms) for 1–20 ms warm transactions. Achieved inside the ETW session (0.1 ms), but not across profiler↔ETW (2–7 ms). Bridge = **NOT VERIFIED**; only one independent anchor available.

## 6. Old vs corrected per-window counts (both retained)

| run / seq | dispatch (ms) | old CSwitch OUT | corrected CSwitch OUT | old font HF | corrected HF (path unresolved) |
|---|---:|---:|---:|---:|---:|
| b1-warm-r1 / -55 | 18.1851 | 26 | 47 | 0 | 19 |
| b1-warm-r1 / -57 | 3.0998 | 0 | 5 | 0 | 9 |
| b1-warm-r1 / -58 | 1.3608 | 0 | 3 | 0 | 0 |
| b1-warm-r2 / -55 | 18.7441 | 0 | 55 | 0 | 24 |
| b1-warm-r2 / -57 | 14.9055 | 0 | 17 | 0 | 7 |
| b1-warm-r2 / -58 | 17.6733 | 0 | 62 | 0 | 2 |
| b1-warm-r3 / -55 | 1.2766 | 0 | 2 | 0 | 0 |
| b1-warm-r3 / -57 | 1.6012 | 0 | 3 | 0 | 2 |
| b1-warm-r3 / -58 | 1.1116 | 0 | 1 | 0 | 1 |

The corrected counts come from `b1-clock-recalibrated.json` (two independent implementations — a full XML scan and a cached-array replay — produced identical numbers). They are **diagnostic only**: the >1 ms bridge uncertainty forbids using them as causal evidence. All HardFault rows have `FileObject` but no resolved `FileName`; font attribution remains NOT VERIFIED.

## 7. Parity reconciliation

- PROVEN: Firefox xul.dll breakpadId, fixture bytes (sha256), startup args, effective profiler features, no-BiDi harness, OS build number 26300.
- NOT PROVEN / DIFFERENT: runner hardware (GHA `windows-latest` VM vs local host), installed-font set, DirectWrite/font-cache state, OS cache state (warm local; cold NOT RUN).
- GHA `/r/static/array.js` 404 is **PROVEN** by the server access log (run 49125630223, `0_cold-font (live).txt` lines 162/168/174). The local B1 404 is code-level inference only — no local HTTP access log was captured.

## 8. Data provenance

- `LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT-ORIGINAL.md` — verbatim pre-correction report.
- `b1-clock-bridge-audit.json`, `b1-clock-recalibrated.json`, `b1-anchor-processstart.json` — new audit/recalculation data (original `b1-matched-*.json` untouched).
- `b1-clock-bridge-audit.json` was produced before the `+07:59`→`+08:00` fix; its QPC-as-FILETIME intermediate residuals are documented as superseded by §4 above.

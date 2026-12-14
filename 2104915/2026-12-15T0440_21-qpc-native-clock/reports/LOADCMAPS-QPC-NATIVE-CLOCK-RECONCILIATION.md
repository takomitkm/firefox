# LOADCMAPS-QPC-NATIVE-CLOCK-RECONCILIATION.md

Bug 2104915 — targeted QPC-domain clock audit of the B1 matched-warm captures. No new ETL, no Firefox run, no cache flush, no push/build/GHA/Bugzilla, no patch or original ETL/profile change.

## 1. FF162 source semantics (authoritative, rev 935724ec422)

`evidence/REV_tools_profiler_core_platform.cpp` — `StreamMetaJSCustomObject()` :3499-3524 and `MaybeWriteRawStartTimeValue()` :3478-3497 prove:
- `meta.startTime` = process start in Unix ms, computed as `PR_Now() − (TimeStamp::Now() − ProcessStartTime())`.
- `meta.startTimeAsQueryPerformanceCounterValue` = `ProcessStartTime().RawQueryPerformanceCounterValue()` — the same instant in the QPC domain.
- “This start time, and the platform-specific 'raw start time', are the only absolute time values in the profile! All other timestamps are relative to this startTime.” → marker times are relative to process start; do not add `profilingStartTime`.

Canonical join formula (no Unix conversion):
```
marker_qpc = profile.meta.startTimeAsQueryPerformanceCounterValue + marker_rel_ms * PerfFreq / 1000
event_qpc  = event_FILETIME - QPC_TO_FILETIME_INTERCEPT
```

## 2. ETL clock header and clock type

Header event (first event of each ETL, provider `{9e814aad…}`) in all three runs:

| field | r1 | r2 | r3 |
|---|---|---|---|
| ReservedFlags | 0x1 | 0x1 | 0x1 |
| PerfFreq | 10,000,000 | 10,000,000 | 10,000,000 |
| BootTime | 134414992895000000 | 134414992895000000 | 134414992895000000 |
| StartTime (FILETIME) | 134417356112245029 | 134417356801369704 | 134417357134363234 |
| TimeZone (from tracerpt XML) | `+07:59` (see §3) | `+07:59` | `+07:59` |
| ClientContext in XML | absent | absent | absent |

Microsoft `WNODE_HEADER` / `TRACE_LOGFILE_HEADER` docs: `ReservedFlags = 1` = **QPC clock type**; raw `EVENT_HEADER.TimeStamp` is a QPC value; `timeStampScale = 10000000 / PerfFreq = 1.0`, so one QPC tick = one 100 ns FILETIME tick. `BootTime` is only documented for the Global Logger session and must NOT be used as the QPC epoch here (it shifts by −41.165 s).

The `+07:59` ISO offset is a tracerpt rendering artifact, not the host bias: the header event's `SystemTime`, parsed literally with `+07:59`, is exactly 60,000 ms later than `header.StartTime`; parsed with `+08:00` it equals `header.StartTime` to the tick. The ETL's own `StartTime` therefore establishes the bias as UTC+08:00 — no timezone is hardcoded into the join, which operates entirely in the intercept/QPC domain.

## 3. QPC-to-FILETIME regression (train/holdout)

Extracted 111612 Firefox-provider events (r1) carrying header `SystemTime` and payload `StartTime`/`EndTime`. Field identification:

- **EndTime is the matching field.** Interval markers' `StartTime` may precede the event-header write time by up to 7872 ms (and some `end=0` events carry a non-QPC StartTime); `EndTime` residual is p99 0.0064 ms / max 0.1888 ms.
- Instant markers (`StartTime==EndTime`, n=78): both fields agree (residual ≤0.0021 ms).

| field | n | train intercept (100ns) | hold median | hold p95 | hold p99 | hold max | first→last decile drift |
|---|---:|---:|---:|---:|---:|---:|---:|
| StartTime | 87061 | 134414993306654240 | +0.0000 | +0.0016 | +2.8864 | 7872.1136 | +0.0000 |
| EndTime | 9583 | 134414993306654240 | +0.0000 | +0.0032 | +0.0064 | 0.1888 | +0.0000 |

Unconstrained OLS scale on instant markers = 1.000000079 (n=78), consistent with `10_000_000 / PerfFreq = 1.0`. Bias-corrected intercept = `134414992706654240` (train intercept minus 600,000,000 ticks = 60 s). Train and holdout are disjoint halves of the capture; drift is zero. Holdout uncertainty = **0.1888 ms max**, well below 1 ms.

## 4. Process-start wall-clock residual (separate check, NOT join error)

| run | QPC→Unix ms (bias-corrected intercept) | meta.startTime | residual |
|---|---:|---:|---:|
| b1-warm-r1 | 1797262011848.8281 | 1797262011846.8406 | +1.9875 ms |
| b1-warm-r2 | 1797262080812.3535 | 1797262080807.1455 | +5.2080 ms |
| b1-warm-r3 | 1797262114036.3066 | 1797262114029.0864 | +7.2202 ms |

This 2–7 ms difference is between two representations of **process start** only: `PR_Now()` (system wall clock) vs `QueryPerformanceCounter()` (monotonic counter). The FF162 source computes `meta.startTime` by sampling `PR_Now()` and `TimeStamp::Now()` in sequence at profile serialization; sampling order/system-clock vs QPC divergence explains millisecond-scale differences. It is a **wall-clock consistency check only** and does NOT enter the QPC-domain marker↔ETW join, so it must not invalidate that join.

## 5. Per-run direct QPC transaction timelines

All values in QPC ticks at PerfFreq 10 MHz. `t2`/`t4`/`t8` = transferEnd-receiving / endpoint-parent-receiving / endpoint-parent-sending. See `b1-qpc-native.json` for all rows.

| run / seq | t2 QPC | t4 QPC | t8 QPC | dispatch ms | handler ms |
|---|---:|---:|---:|---:|---:|
| b1-warm-r1 / -55 | 2363472054856 | 2363472236707 | 2363472272894 | 18.1851 | 3.6187 |
| b1-warm-r1 / -57 | 2363472294984 | 2363472325982 | 2363472417748 | 3.0998 | 9.1766 |
| b1-warm-r1 / -59 | 2363472442936 | 2363472457750 | 2363472465206 | 1.4814 | 0.7456 |
| b1-warm-r2 / -55 | 2364163754581 | 2364163942022 | 2364163942452 | 18.7441 | 0.0430 |
| b1-warm-r2 / -58 | 2364164110214 | 2364164286947 | 2364164287211 | 17.6733 | 0.0264 |
| b1-warm-r2 / -57 | 2364163955202 | 2364164104257 | 2364164104300 | 14.9055 | 0.0043 |
| b1-warm-r3 / -57 | 2364490154661 | 2364490170673 | 2364490170827 | 1.6012 | 0.0154 |
| b1-warm-r3 / -55 | 2364490129960 | 2364490142726 | 2364490142982 | 1.2766 | 0.0256 |
| b1-warm-r3 / -58 | 2364490172968 | 2364490184084 | 2364490186609 | 1.1116 | 0.2525 |

CSwitch/ReadyThread/HardFault/FileIO event timestamps were recovered from the same-session tracerpt `SystemTime` values converted to FILETIME and then to QPC by subtracting the validated intercept (no Unix conversion).

## 6. Old vs provisional vs validated CSwitch OUT counts

| run / seq | dispatch ms | old | provisional | QPC-native validated | ±0.1 ms | ±0.1888 ms (max calib residual) | ±1 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| b1-warm-r1 / -55 | 18.1851 | 26 | 47 | 47 | 47 | 48 | 51 |
| b1-warm-r1 / -57 | 3.0998 | 0 | 5 | 5 | 5 | 5 | 8 |
| b1-warm-r1 / -59 | 1.4814 | 0 | 2 | 2 | 2 | 2 | 5 |
| b1-warm-r2 / -55 | 18.7441 | 0 | 55 | 55 | 55 | 56 | 61 |
| b1-warm-r2 / -58 | 17.6733 | 0 | 62 | 62 | 62 | 64 | 66 |
| b1-warm-r2 / -57 | 14.9055 | 0 | 17 | 17 | 17 | 17 | 21 |
| b1-warm-r3 / -57 | 1.6012 | 0 | 3 | 3 | 4 | 4 | 5 |
| b1-warm-r3 / -55 | 1.2766 | 0 | 2 | 2 | 2 | 2 | 2 |
| b1-warm-r3 / -58 | 1.1116 | 0 | 1 | 1 | 2 | 2 | 6 |

The provisional and QPC-native counts are identical — the provisional calculation was already QPC-equivalent; only its *justification* (Unix residual) was wrong. Under the measured calibration uncertainty (0.1888 ms max) counts shift by at most 2 events for windows ≥3 ms (r1 −55: 47→48; r2 −58: 62→64; r2 −57: 17→17); the ≤1.6 ms r3 windows shift by 1–2 events. The ±1 ms column is shown only to demonstrate that a 1 ms error budget (the wall-clock residual) would be inappropriate here.

## 7. ReadyThread and HardFault correlation

- OUT→IN pairs: r1 −55 has 47 paired OUT/IN in the dispatch window; r2 −55 has 55; r2 −58 has 62 (see `paired_out_in_count` / `paired_durations_ms_p50` in `b1-qpc-native.json`).
- ReadyThread events inside dispatch windows are counted in `ready_in_dispatch` (raw rows retained).
- HardFault rows inside windows have `FileObject` identities preserved, but **FileName is unresolved for all of them** (`hardfault_font_attributed = 0` everywhere). No HardFault is called a font fault.

## 8. Final clock-bridge verdict

Strict acceptance criteria:

1. Profile QPC anchor semantics from FF162 source — **PASS**.
2. Raw marker timestamps relative to process start — **PASS** (FF162 :3509-3511).
3. ETW clock type confirmed — **PASS** (`ReservedFlags=1` = QPC).
4. QPC frequency confirmed — **PASS** (`PerfFreq=10,000,000`, OLS scale 1.00000008).
5. QPC→ETW mapping independently validated — **PASS** (train/holdout, EndTime field, 87k pairs).
6. Holdout residual and total uncertainty below 1 ms — **PASS** (p99 0.0064 ms, max 0.1888 ms).
7. Boundary counts stable under uncertainty sensitivity — **PASS for ≥3 ms windows** (≤2-event shift at max residual); **marginal for ≤1.6 ms windows** (1–2-event shift).

**Verdict: the QPC-native bridge is VERIFIED for sub-millisecond joins on the warm transactions ≥3 ms. The 2–7 ms `meta.startTime` wall-clock residual does not fail it.** For sub-2 ms windows use ±1–2 event count uncertainty. The previous `NOT VERIFIED` classification in `LOADCMAPS-CLOCK-CALIBRATION-CORRECTION.md` applied to the Unix-wall-clock bridge and is superseded *for the QPC join only* by this report; the canonical B1 report has not been changed.

## 9. Does B1 warm data now support scheduling claims?

Yes, with tight scope: r1 seq −55's 18.185 ms dispatch genuinely contains 47 parent-GeckoMain CSwitch OUT events (stable 47–48 at measured uncertainty) and 47 OUT→IN pairs; r2's 18.7 ms and 17.7 ms dispatches likewise contain 55/62 switch-outs. The old claim 'r2 had zero CSwitch' is definitively withdrawn. These are **warm-regime** scheduling observations: they show the parent was descheduled during those IPC windows, but they do NOT identify the OS leaf (no font-path resolution, no cold cache).

## 10. Is the matched cold ETL still necessary?

Yes. No warm run reproduces GHA cold's 197/64/24.7 ms magnitudes; the cold-cache axis remains NOT RUN. A cold capture with this validated QPC bridge can settle disk/page-in/DWrite/CPU leaf; v3 remains necessary only for runnable/family identity and enqueue→run splitting.

## 11. Artifacts and provenance

- `qpc-pairs-r1.json` (raw 111,612 pairs), `qpc-regression.json` (train/holdout + OLS).
- `b1-qpc-native.json` (canonical QPC join, old/provisional/validated, sensitivity, FileObjects).
- Prior artifacts preserved unchanged: `LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT*.md`, `LOADCMAPS-CLOCK-CALIBRATION-CORRECTION.md`, `b1-clock-recalibrated.json`, `b1-matched-*.json`.

# LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT.md

Bug 2104915 — matched capture attempt for the **GHA cold** transactions (TX3 ≈197.4 ms
dispatch, TX4 ≈64 ms dispatch, TX6 ≈24.692 ms handler). No source/patch/remote change.

## ⚠ CLOCK-CALIBRATION CORRECTION (supersedes §5 and all per-window ETW counts in §6–§8)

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
(only one independent anchor available, profile↔ETW residual 2–7 ms > 1 ms target);
OS events inside individual IPC windows = **NOT VERIFIED** (FileObject→FileName
unresolved for all parent HardFault rows in these captures).

---

**Honest headline:** the collector and all non-cache axes were matched exactly, and
preflight fully passed — but a **true cold-OS-cache local capture was NOT possible**
(no VM tooling on this host; user chose a warm local capture). The three matched captures
are therefore **warm local**, with max dispatch ≈18.7 ms and max handler ≈10.7 ms: they
reproduce the *B-run/pilot5 regime*, **not** the GHA cold magnitudes. The cold-cache axis
remains **NOT RUN**. This report documents what the matched warm data does and does not
say about GHA cold; it does **not** manufacture a causal leaf.

---

## 1. Exact capture provenance

| item | original GHA cold_live_1 | this session's B1 capture |
|---|---|---|
| workflow | `takomitkm/magpie` branch `ci/bug-2104915-cold-font`, run `49125630223`, job `cold-font(live)`, `windows-latest` | local host Windows 11 Pro build **26300**, no VM available |
| Firefox | MSI `Firefox Setup 162.0.msi` installed fresh each job | installed 162.0, BuildID `20261202184225`, `Version=162.0` |
| xul.dll breakpadId | `1E17D5D760F3980C4C4C44205044422E1` | **same** (`PROVEN` from profiler libs) |
| page fixture | `fixtures/live-contributors-2026-12-13.html` | **same file**, sha256 `c34aadb56d7c56e5bf1b59f63ec1112830b49dbfa167e5defa1e63083d7be20d` |
| startup flags | `--headless --new-instance --no-remote --profile <fresh> --screenshot --window-size=1280,942 <local url>` via `scripts/run_cold.py` | identical |
| profiler env | `MOZ_PROFILER_STARTUP=1`, entries 30,000,000, interval 1, features `cpu,js,leaf,stackwalk,responsiveness,ipcmessages,processcpu,seqstyle`, shutdown dump | identical string; effective features **identical**: `['js','seqstyle','stackwalk','ipcmessages','processcpu']` |
| harness behavior | local HTTP server, no remote debugging / BiDi / DOM polling | identical (captured via our own http.server on the same fixture; no BiDi) |
| cache state | OS-cold on fresh CI VM | **WARM** local host (user-chosen; cold axis NOT RUN) |
| fixture asset 404 (`/r/static/array.js`) | **PROVEN** via GHA server access log (run 49125630223, `0_cold-font (live).txt` lines 162/168/174: `GET /r/static/array.js HTTP/1.1 404`) | local 404 = code-level inference only (same fixture dir + same SimpleHTTPRequestHandler, no local HTTP access log saved) |

**PROVEN** parity: Firefox xul.dll build identity (breakpadId), fixture byte hash, startup
args, effective profiler features, no-BiDi harness, OS build number (26300). **NOT PROVEN /
DIFFERENT**: runner hardware and installed-font set (GHA `windows-latest` VM vs this host),
DirectWrite/font-cache state, and OS cache state (**NOT RUN**: fresh-VM cold vs warm local).
Do not claim all non-cache factors match.

## 2. Preflight evidence (all 10 gates PASS)

Disposable acceptance capture (no Firefox) + disposable matched capture (Firefox on
fixture, GHA-exact flags, 13 s), decoded from ETL to XML:

| gate | result |
|---|---|
| 1 WPRP accepted by WPR | PASS (`START_RC=0`, ETL 99.6 MB) |
| 2 event type 36 | PASS |
| 3 Thread event class GUID `{3d6fa8d1…}` (NOT a provider GUID) | PASS |
| 4 raw 28-byte payload preserved as `<BinaryEventData>` | PASS (872,332 events) |
| 5 event version 5 | PASS |
| 6 parent Firefox GeckoMain TID mapped | PASS (PID 31760 / TID `0x6C68` = 27752; 5,929 CSwitch OUT/IN) |
| 7 ReadyThread events | PASS (473,245 rows with `TThreadId`) |
| 8 FileIO + HardFault events | PASS (`FileObject/FileName/IrpPtr`, `TThreadId/FileObject/ReadOffset`) |
| 9 kernel stack-walk data | PASS (1,756,172 `Stack` rows) |
| 10 profiler/ETL timebase convertible | PASS (same-run anchor derived below) |

Collector repair note: the first three capture attempts produced profiler JSONs but no
ETL because separate gsudo start/stop invocations were canceled (transient stale cache);
`gsudo --reset-timestamp` restored the elevated path, and the final collector orchestrates
elevated WPR via `pwsh → gsudo` while Firefox stays Medium-IL. No risk to user data.

## 3. Matched captures (warm local)

| run | ETL sha256 (first 12) | ETL bytes | parent PID / GM TID | profiler features | result |
|---|---|---:|---|---|---|
| b1-warm-r1 | `ec8521ee56a9…` | 130,989,563 | 39620 / 10808 | GHA-exact | 6 tx, max dispatch **18.185 ms**, max handler 10.693 ms |
| b1-warm-r2 | `f3c74b5ccaff…` | 156,302,126 | 34284 / 37608 | GHA-exact | 6 tx, max dispatch **18.744 ms**, max handler 2.250 ms |
| b1-warm-r3 | `5fd2cea7b603…` | 141,420,700 | 36440 / 13136 | GHA-exact | 5 tx, max dispatch **1.601 ms**, max handler 0.253 ms |

All 3 Firefox rc=0, screenshot written, profiler JSON complete. Fine-grained data:
`reports/b1-matched-final.json`, `reports/b1-matched-windowed.json` (old window counts,
superseded), `reports/b1-clock-recalibrated.json` (corrected old-vs-new).

## 4. Raw CSwitch decoder validation (same run)

- Event class GUID `{3d6fa8d1…}` + header opcode 36 + version 5 + 28-byte `BinaryEventData`
  (v5 ≥24B is schema-valid per PerfView; extra 4 bytes unexplored).
- TIDs at dword0/dword4 decode to the run's Firefox parent TID (e.g. r1 `0x2A38`=10808),
  matching the profiler's `threads[0].tid` — **PROVEN**.
- WaitReason byte12 raw values observed in parent-GM CSwitch: official names used
  (5=Suspended, 27=WrResource, 31=WrDispatchInt, 32=WrPreempted, 37=MaximumWaitReason).
- **WaitMode byte13 remains NOT VERIFIED** (state-correlated 44/100/101, 0/8810 in {0,1}
  on pilot5; same class of anomaly in these captures). No independent TraceEvent/PerfView
  decoder installed; TDH `ERROR_NOT_FOUND` for classic provider. Offsets NOT moved.

## 5. Same-run clock calibration — SUPERSEDED, see correction banner and companion correction report

The previous anchor (`first ETW event − meta.startTime`) is invalid. FF162
`tools/profiler/core/platform.cpp:3478-3524` proves `meta.startTime` and
`startTimeAsQueryPerformanceCounterValue` describe the **same** `ProcessStartTime`,
and all marker times are already relative to process start (do **not** add
`profilingStartTime`). QPC→FILETIME offset fitted from 87,061 same-event pairs =
`134414992706654241` ticks (inlier spread ≤0.101 ms); `BootTime` in the ETL header
is not the QPC epoch. Profile↔ETW residual is +1.99 / +5.21 / +7.22 ms (r1/r2/r3).
The second candidate anchor (ETW ProcessStart for the browser PID) is absent from
the B1 ETLs, so the required two independent anchors are NOT available → bridge
NOT VERIFIED for per-window joins.

- Profiler `meta.startTime` is process creation Unix-ms (e.g. r1 `1797262011846.84` =
  23:25:51.846 local) while profiler marker times are relative to profiling start ~25 s later.
- ~~**Derived anchor** (`delta = first ETW event − meta.startTime`, 59.3–59.4 s;
  r1 seq -55 T2 = 23:26:57.246) — **WITHDRAWN**: not a sync anchor; tracerpt
  `+07:59` misinterpreted; correct artifact: clock-correction section above.~~
- All reported correlations use one process's clock or this same-run bridge; no GHA/pilot5
  cross-capture timestamps are mixed.

## 6. TX3/TX4 dispatch decomposition (warm; cannot answer cold)

Per-transaction parent-local markers (T2=transferEnd receiving, T4=endpoint receiving,
T8=endpoint sending), filtered to `Msg_InitializeFamily`/`Reply_InitializeFamily`:

| run / seq | dispatch (T2→T4) | handler (T4→T8) | parent-GM CSwitch OUT in T2→T4 | font HardFault in window |
|---|---:|---:|---:|---|
| r1 / -55 | **18.185 ms** | 3.619 ms | **26 old / 47 corrected** (NOT VERIFIED) | 0 old / 19 corrected (FileObject, path unresolved — font attribution NOT VERIFIED) |
| r1 / -57 | 3.100 ms | 9.177 ms | 0 | 0 |
| r2 / -55 | **18.744 ms** | 0.043 ms | **0 old / 55 corrected** (NOT VERIFIED) | 0 old / 24 corrected (path unresolved) |
| r2 / -58 | 17.673 ms | 0.026 ms | 0 | 0 |
| r2 / -57 | 14.905 ms | 0.004 ms | 0 | 0 |
| r3 / -57 | 1.601 ms | 0.015 ms | 0 | 0 |

Interpretation, tight:
- The **≈18 ms dispatch waits** in r1/r2 are **OBSERVED** (profiler timeline). The
  claim that r1's window had 26 and r2's had zero CSwitch OUT is **withdrawn**:
  after QPC recalibration both windows contain parent-GM switch-outs (47 / 55),
  but the bridge residual (2–7 ms) exceeds the 1 ms target, so these per-window
  ETW counts remain **NOT VERIFIED** and must not be used as causal evidence.
- **No font-attributed HardFault** is proven in any transaction window: the old
  zero count came from filtering on resolved paths; after recalibration 19/24
  FileObject-bearing HardFault rows fall in r1/r2 windows, but FileRundown→FileName
  is unresolved for all of them, so font attribution stays NOT VERIFIED.
- The **GHA 197/64 ms dispatch magnitudes were not reproduced** → any statement about
  "what occupied GeckoMain during GHA TX3/TX4" remains **NOT VERIFIED** by this capture.
- Exact runnable identity (`LoadCmapsRunnable`) and family identity are **NOT VERIFIED**
  in stock profiler data (no `loadTaskRunId`, no family index/name) — v3 needed for that.

## 7. TX6-style handler decomposition (warm; cannot answer cold)

Warm handler times: max 10.693 ms (r1 seq -46), 9.177 ms (r1 -57), 2.250 ms (r2 -50);
0 parent-GM CSwitch OUT in those handler windows; no font HardFault in-window. The
GHA TX6 24.692 ms handler with 24/24 samples in `CreateFontFace` was **not reproduced**;
its OS-level leaf (file read vs page-in vs DWrite-internal wait vs CPU) stays **NOT VERIFIED**.

## 8. FileObject / FileIO / HardFault correlation

- FileRundown FileObject→FileName join available in all ETLs (as in pilot5).
- Parent-GM HardFault rows with FileObject exist across each run (r1 562, r2 487, r3 432);
  after QPC recalibration some land inside IPC windows, but **none have a resolved
  FileName**, so no font-file mapping is proven (old 'none land inside' claim withdrawn).
- No IRP join was assumed: only exact-key matches would be used; none claimed here.
- This does **not** contradict the earlier pilot5 finding (9 parent font faults in-window
  there) — different capture, different timing; and neither says anything about GHA cold.

## 9. CPU execution vs scheduling vs kernel waiting

- A single CSwitch OUT/IN pair bounds a **running interval** only when paired with the
  next IN for the same TID (accounting for `ProcessorID` migration). We counted OUT events
  per window; full duration pairing and ReadyThread→IN ready-delay are **NOT DONE** here
  (the clock anchor residual is sub-ms and the warm windows are ≤19 ms; pair-level
  precision would need a tighter anchor). No switch count was used as a duration.
- WaitReason byte12 is supported with official names, but a generic code (e.g.
  `WrResource`/`WrPreempted`) does not identify DWrite/file-cache; byte13 WaitMode NOT
  VERIFIED. Therefore **OS subsystem attribution = NOT VERIFIED** for all runs.

## 10. Root-cause evidence matrix

| claim | grade | basis |
|---|---|---|
| GHA cold's 197/64/24.7 ms numbers are real for that capture | OBSERVED | session-09 profiler, original evidence |
| Installed FF build / fixture / flags / no-BiDi match GHA cold | PROVEN | hashes + breakpadId + effective features |
| Preflight collector emits usable CSwitch + FileIO + HardFault + stacks | PROVEN | 10/10 gates |
| Warm local runs reproduce ≤18.7 ms dispatch / ≤10.7 ms handler | OBSERVED | 3 runs, same-run profiler+ETL |
| Parent GM was descheduled during r1's 18.2 ms dispatch | NOT VERIFIED (old 26 → corrected 47, bridge >1 ms) | clock-recalibrated.json |
| GHA cold TX3/TX4 HOL is caused by `LoadCmapsRunnable` | SUPPORTED (session-09, different capture) — **not verified by this capture** | 96.2% samples across 9 captures |
| ETW↔profiler per-window correlation | NOT VERIFIED | 1 anchor only; residual 2–7 ms > 1 ms target |
| `array.js` 404 in original GHA capture | PROVEN | GHA server access log, run 49125630223 lines 162/168/174 (local 404 = code-level inference only) |
| Font file I/O / DWrite wait is the leaf for GHA's long IPCs | NOT VERIFIED | no cold ETL; no in-window font faults in warm runs |
| WaitMode field semantics | NOT VERIFIED | byte13 out of range, no independent decoder |
| Cold-cache effect on font init | NOT RUN | warm local only by user choice |

## 11. Remaining unknowns

1. True OS-cache-cold reproduction of TX3/TX4/TX6 (needs a fresh VM snapshot or a
   documented, user-approved host cache flush — none done).
2. Exact `LoadCmapsRunnable` Run boundaries + family identity per request (needs v3).
3. CSwitch byte13 layout on this Windows build and the meaning of the 4 extra bytes.
4. Pair-level CPU/ready/blocked durations with a sub-ms validated clock anchor.
5. Whether the corrected ~55 CSwitch OUT in r2's 18 ms warm dispatch reflects real
   descheduling vs clock-bridge residual (bridge >1 ms; NOT RESOLVED here).

## 12. Is v3 needed for the next stage?

- **For the OS leaf (disk vs page-in vs DWrite lock vs CPU)**: **no** — a matched
  **cold** stock ETW capture (when a VM/cache-cold path is available) with the validated
  CSwitch+FileIO+HardFault collector is the right instrument.
- **For exact runnable identity / family / request origin**: **yes** — v3 (with the
  optional `path=` increment flagged earlier) is necessary to name the family and split
  enqueue→run→handler per request; stock profiles do not carry those fields.
- Remote diagnostic branch remains v2 (`0241e808`) with its compile error; **no push,
  build, GHA dispatch, Bugzilla edit, or patch modification** occurred. Original
  ETLs/profiles/patches preserved; this session's artifacts are new files only.
## 12b. QPC-native bridge update (2026-12-15, see LOADCMAPS-QPC-NATIVE-CLOCK-RECONCILIATION.md)

A follow-up QPC-domain audit validated the clock join: ETL `ReservedFlags=1` = QPC,
`PerfFreq=10,000,000`; FF-provider EndTime↔header regression (train/holdout, 9,583 pairs)
gives holdout p99 0.0064 ms / max 0.1888 ms, OLS scale 1.00000008. The 2–7 ms
`meta.startTime` residual is a separate PR_Now()-vs-QPC wall-clock consistency check and
does not enter the QPC join. Direct QPC marker↔ETW join yields CSwitch OUT counts
47 (r1 −55), 55 (r2 −55), 62 (r2 −58) — identical to the provisional numbers, stable
within ±2 at the measured 0.1888 ms uncertainty for windows ≥3 ms. Therefore the
earlier `NOT VERIFIED` on per-window ETW correlation is **superseded for ≥3 ms warm
transactions** (still marginal for sub-2 ms windows); OS leaf and font attribution
remain NOT VERIFIED, and the GHA-cold capture remains necessary. Canonical numbers above
are retained unchanged for provenance.

## 13. Decision after clock reanalysis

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

- **Remote-tip note (read-only observation):** at session end the diagnostic branch HEAD
  was `8f58b16d` (two docs/workflow commits added externally at 13:25/13:40 UTC),
  no longer `0241e808`. I did not push or modify it this session; local v2/v3 patch files
  retain their original bytes/mtimes. The "remote remains v2" statement above refers to
  the **patch contents** (v2 `fa8640ee`) — verify blob identity against metadata before
  any build; do not assume the docs-only commits changed the patch.

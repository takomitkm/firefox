# LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT.md

Bug 2104915 — matched capture attempt for the **GHA cold** transactions (TX3 ≈197.4 ms
dispatch, TX4 ≈64 ms dispatch, TX6 ≈24.692 ms handler). No source/patch/remote change.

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
| fixture asset 404 (`/r/static/array.js`) | present in original (stringTable contains `array.js`) | same 404 — parity, not divergence |

**PROVEN** parity: Firefox build identity, fixture bytes, startup args, profiler features,
no-BiDi harness. **NOT RUN**: OS-file-cache-cold / fresh VM snapshot.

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
`reports/b1-matched-final.json`, `reports/b1-matched-windowed.json`.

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

## 5. Same-run clock calibration

- Profiler `meta.startTime` is process creation Unix-ms (e.g. r1 `1797262011846.84` =
  23:25:51.846 local) while profiler marker times are relative to profiling start ~25 s later.
- **Derived anchor**: `delta = first ETW event absolute − meta.startTime` per run
  (r1 59,377.7 ms, r2 59,329.8 ms, r3 59,407.2 ms). Applying `abs = Unix(meta.startTime
  + delta + marker_rel_ms)` places T2/T4/T8 inside the ETL window (r1 seq -55: T2
  = 23:26:57.246) — **SUPPORTED** (anchor from first event, residual sub-ms unverified).
- All reported correlations use one process's clock or this same-run bridge; no GHA/pilot5
  cross-capture timestamps are mixed.

## 6. TX3/TX4 dispatch decomposition (warm; cannot answer cold)

Per-transaction parent-local markers (T2=transferEnd receiving, T4=endpoint receiving,
T8=endpoint sending), filtered to `Msg_InitializeFamily`/`Reply_InitializeFamily`:

| run / seq | dispatch (T2→T4) | handler (T4→T8) | parent-GM CSwitch OUT in T2→T4 | font HardFault in window |
|---|---:|---:|---:|---|
| r1 / -55 | **18.185 ms** | 3.619 ms | **26** (raw reasons incl. 0/5/27/32 — generic) | 0 |
| r1 / -57 | 3.100 ms | 9.177 ms | 0 | 0 |
| r2 / -55 | **18.744 ms** | 0.043 ms | 0 | 0 |
| r2 / -58 | 17.673 ms | 0.026 ms | 0 | 0 |
| r2 / -57 | 14.905 ms | 0.004 ms | 0 | 0 |
| r3 / -57 | 1.601 ms | 0.015 ms | 0 | 0 |

Interpretation, tight:
- The **≈18 ms dispatch waits** in r1/r2 are **OBSERVED**, with r1's 26 parent-GM CSwitch
  OUT events showing the parent was descheduled during that window; r2's 18.7 ms window
  shows **no** parent-GM CSwitch — so even within warm runs the mechanism varies
  (scheduling vs in-thread work), and neither establishes the GHA 197 ms leaf.
- **No font-data HardFault** falls in any transaction window in these warm runs.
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
- Parent-GM HardFault rows with FileObject exist across each run (r1 562, r2 487, r3 432
  file-mapped faults) but **none land inside the IPC windows** in these warm captures.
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
| Parent GM was descheduled during r1's 18.2 ms dispatch | OBSERVED (26 CSwitch OUT) | windowed CSwitch count |
| GHA cold TX3/TX4 HOL is caused by `LoadCmapsRunnable` | SUPPORTED (session-09, different capture) — **not verified by this capture** | 96.2% samples across 9 captures |
| Font file I/O / DWrite wait is the leaf for GHA's long IPCs | NOT VERIFIED | no cold ETL; no in-window font faults in warm runs |
| WaitMode field semantics | NOT VERIFIED | byte13 out of range, no independent decoder |
| Cold-cache effect on font init | NOT RUN | warm local only by user choice |

## 11. Remaining unknowns

1. True OS-cache-cold reproduction of TX3/TX4/TX6 (needs a fresh VM snapshot or a
   documented, user-approved host cache flush — none done).
2. Exact `LoadCmapsRunnable` Run boundaries + family identity per request (needs v3).
3. CSwitch byte13 layout on this Windows build and the meaning of the 4 extra bytes.
4. Pair-level CPU/ready/blocked durations with a sub-ms validated clock anchor.
5. Whether the 18 ms warm dispatch in r2 with zero CSwitch is CPU-bound or sub-ms
   scheduling not resolved at 1 ms profiler resolution.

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
- **Remote-tip note (read-only observation):** at session end the diagnostic branch HEAD
  was `8f58b16d` (two docs/workflow commits added externally at 13:25/13:40 UTC),
  no longer `0241e808`. I did not push or modify it this session; local v2/v3 patch files
  retain their original bytes/mtimes. The "remote remains v2" statement above refers to
  the **patch contents** (v2 `fa8640ee`) — verify blob identity against metadata before
  any build; do not assume the docs-only commits changed the patch.

# 2104915/phase-22

Bug 2104915 phase 22 — ETW ABI correction, 7-ETL reanalysis, experiment-matrix design.
No new Firefox run, no cache manipulation, no diagnostic build, no patch/Bugzilla change.
All original ETL/profiler artifacts untouched; fork copy is text/CSV/JSON only.

## What was done
1. **ETW ABI v2** (`scripts/etw_header_reader_v2.py`): Windows-SDK structures
   (`ETW_BUFFER_CONTEXT` 4B, `EVENT_TRACE` 88B, `EVENT_TRACE_LOGFILEW.LogfileHeader`
   at offset 120) with **no `from_address(...-8)` compensation**. `assert_layout()`
   checks sizeof/alignment/offsets. `scripts/selftest_etw_v2.py` covers all 7 ETLs,
   findall 1/2/3 groups, empty/duplicate/incomplete, finditer, unknown clock,
   invalid path; all PASS.
2. **All 7 ETLs reparsed** via official `OpenTraceW` → `etl-header-v2.json`,
   `etl-integrity-v2.json`, `etl-parser-diff.json`, `etl-reparse-summary.md`.
   7/7 QPC, PerfFreq 10MHz, scale 1.0, TZ Bias -480, 0 lost events/buffers,
   SHA256 match historical ledger.
3. **Event-level audit** via `ProcessTrace` + raw QPC timestamps
   (`scripts/etw_event_audit.py`): 38.9M events scanned, CSwitch (Thread class
   opcode 36 v5 28B) OUT/IN pairing for parent/content GeckoMain TIDs, official
   WaitReason names, WaitMode byte 13 NOT VERIFIED, 0 timestamp regressions.
   ReadyThread raw offset NOT VERIFIED → counts null.
4. **HardFault correlation** (`hardfault-file-correlation.csv`): 1,481 parent-GM
   HardFault rows from the 3 B1 captures (cached raw arrays; FileObject preserved,
   FileName unresolved → font attribution NOT VERIFIED). FileIO/DiskIO join is
   `fileio-font-correlation.csv` = NOT REPARSED for all (disk limit: ~23 GB free;
   decoded XML only exists for 3 B1s and the cached join was not re-extracted).
5. **Experiment matrix** A1–A5 / B1–B3 designed (`capture-matrix.csv`,
   `capture-environment.json`), frozen fixture sha256 verified, GHA workflow
   available — but **no run executed**, all conditions PENDING AUTHORIZATION.
6. **IPC timelines** (`ipc-timeline-all.csv`, `loadcmaps-runnable-timeline.csv`,
   `font-init-stage-breakdown.csv`, `parent-content-cross-process-timeline.json`)
   and per-condition `statistical-summary.csv`; unverifiable fields explicitly
   marked NOT_AVAILABLE / NOT VERIFIED.
7. `root-cause-evidence-matrix.md` grades each hypothesis; `final-report.md`
   follows the requested structure; `SHA256SUMS.txt` covers all new files.

## Key verdicts
- A (parent LoadCmapsRunnable HOL): SUPPORTED mechanically, NOT VERIFIED as the
  direct cause of GHA TX3/TX4 (no GHA-cold ETL / instrumentation).
- B (cold DirectWrite/font I/O): partly supported, OS-cache-cold NOT RUN.
- C (BiDi harness): OBSERVED interference, unquantified without matched matrix.
- D (stacking): SUSPECTED; E (not reproduced): not applicable until cold matrix runs.

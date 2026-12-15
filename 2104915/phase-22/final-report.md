# Firefox Bug 2104915 — Phase 22 final report

Scope: targeted follow-up to `2104915/diagnostic-next/final-report.md`. No new
Firefox run, no cache flush, no diagnostic build, no Bugzilla edit, no patch change.
All original ETL/profiler artifacts untouched. Fork artifacts from this round are
text/CSV/JSON only; original ETLs and raw profiler JSON stay in the local secure
workspace.

## 1. Executive summary
- ETW ctypes ABI corrected to Windows SDK layouts with **no manual offset
  compensation**. `ETW_BUFFER_CONTEXT`=4B, `EVENT_TRACE`=88B,
  `EVENT_TRACE_LOGFILEW.LogfileHeader` at offset 120. Self-tests pass on x64.
- All **7 historical ETLs** reparsed through official `OpenTraceW`: 7/7 QPC,
  PerfFreq=10 MHz, scale=1.0, TimeZone Bias=-480, EventsLost=0, BuffersLost=0,
  EndTime>StartTime, no timestamp regressions, SHA256 match historical ledger.
- Event-level audit consumed 38.9 M events across 7 ETLs via official
  `ProcessTrace` with RAW timestamps. Parent/Content GeckoMain CSwitch OUT/IN
  are almost fully paired (e.g. pilot5 parent 8,951/8,951 out/in, 8,950 paired);
  median off-CPU 0.37–0.55 ms; CPU migrations common. WaitReason byte-12 uses
  the official enum; byte-13 WaitMode remains NOT VERIFIED; 28-byte payload retained.
- HardFault correlation covers the 4 B1 ETLs with decoded XML (2,161 parent-GM
  rows, including b1-preflight2; FileObject preserved, FileName unresolved → no
  font attribution). FileIO/DiskIO join produced 0 rows (no FileRundown path
  resolved) and the other 3 ETLs remain NOT REPARSED (disk headroom ~23 GB).
- Experiment matrix A1–A5 / B1–B3 is designed with frozen fixture verification,
  but **no run executed**: isolated cold VM/runner authorization is pending.
  A/B conditions are marked PENDING AUTHORIZATION, not silently downgraded.
- Root-cause verdict: A (parent HOL) SUPPORTED but not proven for GHA; B (cold
  font I/O) partly supported but NOT VERIFIED; C (BiDi) OBSERVED interference
  but unquantified; D plausible; no root cause promoted to PROVEN.

## 2. Repository / branch / commit state
See `git-state.txt` (phase-22 copy): branch `bug-2104915-artifacts`, start HEAD
`be1eecde89e8cb880868b7981fac62129e143aa7`, clean worktree, 0/0 with local
`origin` ref. `2104915/phase-22/` is the only new directory.

## 3–4. Historical inheritance (summary)
See `root-cause-evidence-matrix.md` and `2104915/diagnostic-next/evidence-inventory.md`.
Withdrawn: content-visibility root cause, parent-not-sampled, parent-spent-922ms-on-font,
repro.html reproducing 929ms, CSwitch=0, pilot5↔GHA provenance, first-ETW anchor.
Still valid and separated: r1 glyph fallback 922.91ms (1 transaction, 923 samples,
~6.6ms Content CPU), GHA CSS-family 294ms/6 tx/max 197.4ms (TX3≈197.125 dispatch,
TX4≈64.029 dispatch, TX6≈24.692 handler), B1/B2/B3 no-BiDi warm 12.7/13.3/25.2ms.

## 5. ETL header and timestamp validation
- `scripts/etw_header_reader_v2.py`: SDK structures, no `-8` address hack;
  `scripts/selftest_etw_v2.py`: findall 1/2/3 groups + empty/duplicate/incomplete,
  finditer, 32/64-bit layout assertions, unknown-clock failure, invalid path,
  all 7 ETL header checks.
- Outputs: `etl-abi-layout.json`, `etl-header-v2.json`, `etl-integrity-v2.json`,
  `etl-parser-diff.json`, `etl-reparse-summary.md`.
- v1↔v2 header comparison on 3 shared ETLs: 0 differing fields. v2 additionally
  covers pilot5/negctl/pilot4; all fields in decimal+hex where applicable.

## 6. Event-level audit
- `scripts/etw_event_reader.py` / `etw_event_audit.py`: official EVENT_RECORD
  consumer with `PROCESS_TRACE_MODE_RAW_TIMESTAMP`, no XML. Outputs
  `etl-event-audit.json`, `thread-scheduling.csv`, `csw-pairs-*.json`.
- CSwitch schema: Thread event class `{3d6fa8d1-…}`, opcode 36, v5, 28B raw;
  WaitReason byte 12 (official names), WaitMode byte 13 **NOT VERIFIED**,
  OldThreadState byte 14; bytes 24–27 preserved.
- ReadyThread raw MOF offset could not be independently validated → counts marked
  NOT VERIFIED in `thread-scheduling.csv`; no ready-delay numbers are claimed.
- HardFault: `hardfault-file-correlation.csv` (4 B1 ETLs, 2,161 rows, FileObject
  only); FileIO/DiskIO: `fileio-font-correlation.csv` has 0 resolved rows / other
  3 ETLs NOT REPARSED. No font-path attribution without a resolved `Windows\Fonts` path.

## 7. Experiment matrix (not executed)
`capture-matrix.csv` / `capture-environment.json`: frozen fixture
`live-contributors-2026-12-13.html` verified sha256 `c34aadb56d7c…`; GHA workflow
`takomitkm/magpie/.github/workflows/font-cold.yml` active, historical run
49125630223. Local host has stock Firefox 162.0 + WPR but no VM snapshot and no
diagnostic build. All A/B conditions PENDING AUTHORIZATION for a fresh isolated
runner; none marked RUN. B2 additionally NOT VERIFIED FIXTURE (no deterministic
WhichPrefFontSupportsChar fixture found).

## 8–9. IPC timelines and statistics
- `ipc-timeline-all.csv`, `loadcmaps-runnable-timeline.csv`,
  `font-init-stage-breakdown.csv`, `parent-content-cross-process-timeline.json`.
- LoadCmapsRunnable exact boundaries, family identity, per-stage
  CreateFontFace/TryGetFontTable/ReadCMAP durations: **NOT VERIFIED** without
  compiled instrumentation; left blank/NOT_AVAILABLE rather than inferred.
- `statistical-summary.csv`: per-condition n/tx/IPC wall/median/p90/p95/max,
  CSwitch counts, source and limitations. Cold and warm never pooled.

## 10–11. Root cause and verification checklist
See `root-cause-evidence-matrix.md`. Verification:
- [x] ETW_BUFFER_CONTEXT/EVENT_TRACE/EVENT_RECORD SDK layouts + no offset hack
- [x] 7 ETLs reparsed + selftests pass + SHA256 verified
- [x] CSwitch 28B schema + WaitMode NOT VERIFIED + official WaitReason names
- [x] CSwitch OUT/IN pairing across 7 ETLs; ReadyThread delay NOT VERIFIED
- [x] HardFault correlation for 4 B1 ETLs (2,161 rows), FileIO 0 resolved / 3 ETLs NOT REPARSED, clearly scoped
- [x] pilot5/GHA/B1 provenance kept distinct
- [ ] A1–A5 / B1–B3 runs: PENDING AUTHORIZATION (no cold runner dispatch)
- [x] Independent capture ID per planned condition (matrix IDs, not executed)
- [ ] n=3 per condition: NOT RUN
- [x] IPC timeline delivered with unverifiable fields marked
- [x] Per-condition statistics, not just max
- [x] Hypotheses graded PROVEN/OBSERVED/SUPPORTED/SUSPECTED/NOT VERIFIED
- [x] SHA256SUMS for all new files

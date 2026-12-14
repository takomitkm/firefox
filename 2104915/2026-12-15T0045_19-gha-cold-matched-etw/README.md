# 2026-12-15T0045_19-gha-cold-matched-etw

Bug 2104915 B1: matched-GHA-cold attempt at an ETW + Gecko profiler capture.
Text/report artifacts only (no ETL/profiler JSON/PNG; those stay local).

## Honest outcome
- Collector + all non-cache axes matched GHA cold exactly (same FF162 xul breakpadId,
  same fixture bytes, same flags, same effective profiler features, no BiDi).
  Preflight passed 10/10 gates (CSwitch class GUID + version 5 + 28B raw payload,
  ReadyThread, FileIO/HardFault, stacks, profiler/ETL time bridge).
- **True cold-OS-cache capture NOT RUN** (no VM tooling on this host; user chose warm).
  Three warm local runs show dispatch <=18.7 ms / handler <=10.7 ms — the
  B-run/pilot5 regime, not GHA cold 197/64/24.7 ms. Cold-cache leaf NOT VERIFIED.
- 10-gate detail, provenance table, per-TX windows, CSwitch counts, and evidence
  matrix: `reports/LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT.md` (12 sections).

## Fine-grained data
- `b1-matched-analysis.json` (185 KB): parent IPC rows + CSwitch OUT/IN + intervals,
  ReadyThread counts, font HardFaults per run.
- `b1-matched-final.json` (154 KB): corrected per-transaction T2/T4/T8 pairing
  (dispatch = T4-T2, handler = T8-T4) + parent-GM CSwitch totals.
- `b1-matched-windowed.json` (6 KB): same-run clock-anchor conversion and CSwitch
  counts inside each transaction window; r1 seq -55 has 26 parent-GM CSwitch OUT,
  r2/r3 windows have 0; no font HardFault in any warm window.
- `b1-matched-tx-slim.json` is a 918-byte summary of a superseded 6.6 MB intermediate
  (`b1-matched-tx.json`, tx_pairs=0 because keyed by seq+side while transferEnd has
  side=unknown). Raw arrays remain local only; the script is retained for the trail.

## Collector / analysis scripts
`capture_b1.py` (original, gsudo path issues), `capture_b1_pwsh.py` (working:
`pwsh -NoProfile -Command "& '<gsudo>' '<bat>'"`), `FFIPC-B1.wprp`, elevated/start
bats, preflight decoder + gates 6-10 checker, and the four analysis passes.
ETL text logs (etl-info/pids/wpr-start/wpr-stop) prove what ran without binaries.

No push/build/GHA/Bugzilla/school/patch change; original ETLs/profiles preserved.
The report's "Remote-tip note" records that the diagnostic branch HEAD had moved
externally to `8f58b16d` (docs/workflow commits) — patch contents still v2.

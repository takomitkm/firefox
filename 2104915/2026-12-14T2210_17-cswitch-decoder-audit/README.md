# 2026-12-14T2210_17-cswitch-decoder-audit

fontipc-2104915-etw: CSwitch decoder verification + dynamic-branch evidence audit.

## What this session found (correction)

- The prior "0 CSwitch captured / wait attribution NOT RUN" claim was **WRONG**.
- Whole-trace EventGuid analysis: header Opcode=36 splits into 1,758,449 events with
  `{3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c}` (classic NT Kernel Thread provider = CSwitch)
  and 52,304 with `{90cbdc39-...}` (FileIo/FileRundown — the earlier "52,305" confusion).
- tracerpt emitted these classic MOF events as `<Provider />` + raw `<BinaryEventData>`
  (no decoded field names), so string/field-name greps missed them entirely.
- Raw payload uniformly 28 bytes; thread IDs unambiguous: dword0=NewThreadId,
  dword4=OldThreadId. Parent GeckoMain: 8,810 switch-outs / 8,885 switch-ins;
  per-TX switch-outs 2/12/24/5/47/52 (analysis/cswitch-final.json).
- Payload vs PerfView authoritative MOF (`kerneltraceeventparser.mof` class CSwitch):
  TIDs + WaitReason(byte12)/State(byte14) plausible; byte13 (WaitMode) conflicts and
  length is 28B vs 20/24B -> **field-level wait-reason semantics NOT VERIFIED**
  (no PerfView/xperf/WPA installed; TDH ERROR_NOT_FOUND for classic provider).
- No "Execution" wait reason invented; extended codes 25/27/31/32/37 left numeric.
- TX3/TX4 "dispatched exactly at Run boundary" downgraded to sampled/timestamp inference.
- TX4 inner-fast-path runtime proof = NOT VERIFIED (A source-branch + B duration-consistent
  != C runtime-proven); minimal v3 increment fields identified but NOT applied.

## Files

- `reports/LOADCMAPS-CSWITCH-DECODER-AND-DYNAMIC-BRANCH-AUDIT.md` — the deliverable
  (opcode verdict table, raw event sample, schema comparison, wait-state interpretation,
  TX branch evidence matrix, B1 preflight, v3 recommendation).
- `reports-amended/` — the four prior reports + gates JSON with retraction banners
  applied (current evidence state; originals preserved in sessions 11-15 folders).
- `analysis/cswitch-*.json` — per-TX breakdowns + slim event summary (full 5.8MB
  per-event JSON kept local; per-tx/per-tx-corrected are intermediate passes,
  superseded by cswitch-final).
- `scripts/cswitch_*.py` — the EventGuid classifier, raw decoder (three iterations
  kept for lineage; cswitch_final_decode.py is the authoritative one).

## Not included (text-only convention)

Binary ETLs, the 10 GB tracerpt XML, screenshots — hashed in the session-11 manifest.

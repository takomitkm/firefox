# 2026-12-15T0440_21-qpc-native-clock

Bug 2104915 — QPC-native clock-bridge reconciliation for the B1 warm captures.
No new ETL, no Firefox run, no cache flush, no push/build/GHA/Bugzilla, no patch or
original ETL/profile change (this artifacts push is the standing rule exception).

## Verdict
- ETL header: `ReservedFlags=0x1` = **QPC** (Microsoft WNODE_HEADER docs),
  `PerfFreq=10,000,000` => 1 QPC tick = 1 FILETIME 100ns tick. `BootTime` is not
  valid for this trace mode (would shift -41.165 s).
- `+07:59` is a tracerpt rendering artifact: header event SystemTime parsed at
  +08:00 equals `header.StartTime` to the tick; +07:59 is exactly 60 s off.
- QPC->FILETIME regression on 111,612 FF-provider events: header timestamp matches
  payload **EndTime** (not StartTime). Train/holdout (9,583 pairs): median 0,
  p95 0.0032 ms, p99 0.0064 ms, max 0.1888 ms, drift 0. OLS scale 1.00000008.
- The 2-7 ms `meta.startTime` residual is a PR_Now()-vs-QPC process-start
  wall-clock consistency check ONLY; it does not enter the QPC join.
- Direct QPC join reproduces 47/55/62 CSwitch OUT (r1 -55 / r2 -55 / r2 -58),
  identical to provisional; stable within 2 events at the measured 0.1888 ms
  uncertainty for windows >=3 ms (marginal 1-2 events for <=1.6 ms r3 windows).
- **Bridge VERIFIED for sub-ms joins on >=3 ms warm transactions** (criteria 1-6
  PASS, 7 PASS for >=3 ms). Canonical report got a scoped §12b pointer; its old
  NOT VERIFIED text is preserved for provenance.

## Files
- `reports/LOADCMAPS-QPC-NATIVE-CLOCK-RECONCILIATION.md` — 11-section audit.
- `reports/LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT-canonical-updated.md` — canonical
  report with the new scoped §12b QPC-native update (numbers unchanged).
- `reports/b1-qpc-native.json` — canonical QPC join (old/provisional/validated +
  boundary sensitivity + FileObject identities).
- `reports/qpc-regression.json` — train/holdout regression + OLS scale.
- `reports/qpc-pairs-r1-slim.json` — slim summary of the 111,612 raw pairs
  (raw ~10 MB file retained locally only).
- `scripts/` — header dump, pair extraction, regression, join, report generator.

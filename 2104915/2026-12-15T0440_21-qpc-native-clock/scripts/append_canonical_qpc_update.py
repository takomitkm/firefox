#!/usr/bin/env python3
"""Append a scoped QPC-native update pointer to the canonical B1 report."""
from pathlib import Path
p = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/reports/LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT.md")
t = p.read_text(encoding="utf-8")
anchor = "## 13. Decision after clock reanalysis"
add = """## 12b. QPC-native bridge update (2026-12-15, see LOADCMAPS-QPC-NATIVE-CLOCK-RECONCILIATION.md)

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

"""
if anchor not in t:
    raise SystemExit("anchor missing")
if "QPC-native bridge update" in t:
    raise SystemExit("already appended")
t = t.replace(anchor, add + anchor, 1)
p.write_text(t, encoding="utf-8")
print("canonical report updated with scoped QPC-native pointer")

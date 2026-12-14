#!/usr/bin/env python3
"""Mark the remaining superseded §5 lines and unknown-5 explicitly as withdrawn."""
from pathlib import Path
p = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/reports/LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT.md")
t = p.read_text(encoding="utf-8")
reps = [
    ("- **Derived anchor**: `delta = first ETW event absolute − meta.startTime` per run\n  (r1 59,377.7 ms, r2 59,329.8 ms, r3 59,407.2 ms). Applying `abs = Unix(meta.startTime\n  + delta + marker_rel_ms)` places T2/T4/T8 inside the ETL window (r1 seq -55: T2\n  = 23:26:57.246) — **SUPPORTED** (anchor from first event, residual sub-ms unverified).",
     "- ~~**Derived anchor** (`delta = first ETW event − meta.startTime`, 59.3–59.4 s;\n  r1 seq -55 T2 = 23:26:57.246) — **WITHDRAWN**: not a sync anchor; tracerpt\n  `+07:59` misinterpreted; correct artifact: clock-correction section above.~~"),
    ("5. Whether the 18 ms warm dispatch in r2 with zero CSwitch is CPU-bound or sub-ms\n   scheduling not resolved at 1 ms profiler resolution.",
     "5. Whether the corrected ~55 CSwitch OUT in r2's 18 ms warm dispatch reflects real\n   descheduling vs clock-bridge residual (bridge >1 ms; NOT RESOLVED here)."),
]
for old, new in reps:
    if old not in t:
        raise SystemExit("missing: " + old[:70])
    t = t.replace(old, new, 1)
p.write_text(t, encoding="utf-8")
print("withdrawn anchors marked")

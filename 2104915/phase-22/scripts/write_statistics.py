#!/usr/bin/env python3
"""Per-condition statistics. Historical data only; no new captures this round."""
from __future__ import annotations
import csv
import json
import statistics as st
from pathlib import Path

P = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-repo/2104915/phase-22")
SRC = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/reports")
q = json.loads((SRC / "b1-qpc-native.json").read_text(encoding="utf-8"))


def pct(xs, p):
    s = sorted(xs)
    return round(s[min(len(s) - 1, int(len(s) * p / 100))], 4)


rows = []
# B1 warm QPC-native runs (three independent captures, warm OS cache, no BiDi)
for tag in ("b1-warm-r1", "b1-warm-r2", "b1-warm-r3"):
    disp = [t["dispatch_ms"] for t in q[tag]["transactions"]]
    hand = [t["handler_ms"] for t in q[tag]["transactions"]]
    csw = [t["validated_csw_out_dispatch"] for t in q[tag]["transactions"]]
    rows.append({
        "group": tag, "condition": "warm OS / fresh profile / no BiDi", "n_runs": 1,
        "tx_count": len(disp), "ipc_wall_total_ms": round(sum(disp) + sum(hand), 4),
        "dispatch_median_ms": round(st.median(disp), 4), "dispatch_p90_ms": pct(disp, 90),
        "dispatch_p95_ms": pct(disp, 95), "dispatch_max_ms": max(disp),
        "handler_median_ms": round(st.median(hand), 4), "handler_max_ms": max(hand),
        "csw_out_total": sum(csw), "csw_out_max": max(csw),
        "font_hardfaults": sum(t["hardfault_font_attributed"] for t in q[tag]["transactions"]),
        "source": "B1 warm capture, QPC-native join (phase 21)",
        "limitations": "warm only; cold candidate NOT RUN; n=1 capture per row",
    })

# Historical GHA cold: 6 tx, 294.0ms total, max 197.4ms; TX3 dispatch 197.125,
# TX4 dispatch 64.029, TX6 handler 24.692 (from Bugzilla Comment 5 + session 09).
rows.append({
    "group": "GHA cold live (run 49125630223)", "condition": "cold candidate / fresh profile / no BiDi",
    "n_runs": 3, "tx_count": 6, "ipc_wall_total_ms": 294.0,
    "dispatch_median_ms": "NOT_AVAILABLE", "dispatch_p90_ms": "NOT_AVAILABLE",
    "dispatch_p95_ms": "NOT_AVAILABLE", "dispatch_max_ms": 197.4,
    "handler_median_ms": "NOT_AVAILABLE", "handler_max_ms": 24.692,
    "csw_out_total": "NOT_AVAILABLE", "csw_out_max": "NOT_AVAILABLE",
    "font_hardfaults": 0,
    "source": "Bugzilla Comment 5 + session 09 profiler (GHA cold_live_1/2/3)",
    "limitations": "no GHA-cold ETL; per-TX CSwitch belongs to pilot5 only; TX3/TX4 dispatch from marker decomposition",
})

# Original r1 (content-side, BiDi present)
rows.append({
    "group": "original r1 (2026-12-13)", "condition": "live page / ~400ms BiDi polling",
    "n_runs": 1, "tx_count": 1, "ipc_wall_total_ms": 922.91,
    "dispatch_median_ms": "NOT_AVAILABLE", "dispatch_p90_ms": "NOT_AVAILABLE",
    "dispatch_p95_ms": "NOT_AVAILABLE", "dispatch_max_ms": 922.91,
    "handler_median_ms": "NOT_AVAILABLE", "handler_max_ms": "NOT_AVAILABLE",
    "csw_out_total": "NOT_AVAILABLE", "csw_out_max": "NOT_AVAILABLE",
    "font_hardfaults": 0,
    "source": "Bugzilla Comment 5/6 (923/930 samples, Content CPU delta ~6.6ms)",
    "limitations": "parent work NOT attributable; BiDi interference suspected but unquantified",
})

with (P / "statistical-summary.csv").open("w", encoding="utf-8", newline="") as fh:
    keys = list(rows[0])
    w = csv.DictWriter(fh, fieldnames=keys)
    w.writeheader()
    w.writerows(rows)
print("wrote statistical-summary.csv rows:", len(rows))

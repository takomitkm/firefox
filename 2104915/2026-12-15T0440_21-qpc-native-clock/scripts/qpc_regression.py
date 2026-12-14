#!/usr/bin/env python3
"""Train/holdout regression: FF-provider QPC payload vs ETW header FILETIME.

Fits filetime = intercept + scale * qpc with scale constrained by ETL PerfFreq
(10MHz => scale = 1.0), reports both StartTime and EndTime payload candidates.
"""
from pathlib import Path
import json
import statistics as st

P = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/reports/qpc-pairs-r1.json")
pairs = json.loads(P.read_text(encoding="utf-8"))


def pct(xs, p):
    s = sorted(xs)
    return s[min(len(s) - 1, int(len(s) * p / 100))]


def analyse(name, key, scale=1.0):
    valid = [r for r in pairs if r.get(key, 0) > 0]
    # time-ordered already (XML order); split half
    n = len(valid)
    cut = n // 2
    train, hold = valid[:cut], valid[cut:]
    off_train = [r["ft"] - scale * r[key] for r in train]
    inter = int(st.median(off_train))
    res_hold = [(r["ft"] - (inter + scale * r[key])) / 10000.0 for r in hold]  # ms
    res_all = [(r["ft"] - (inter + scale * r[key])) / 10000.0 for r in valid]
    # drift: intercept of first decile vs last decile
    k = max(1, n // 10)
    inter_first = int(st.median([r["ft"] - scale * r[key] for r in valid[:k]]))
    inter_last = int(st.median([r["ft"] - scale * r[key] for r in valid[-k:]]))
    print(f"\n=== {name}: n={n} scale={scale} ===")
    print(f"  train intercept (median) = {inter}")
    print(f"  hold residual median={st.median(res_hold):+.6f}ms "
          f"p95={pct(res_hold,95):+.6f}ms p99={pct(res_hold,99):+.6f}ms max={max(res_hold):+.6f}ms")
    print(f"  all  residual median={st.median(res_all):+.6f}ms "
          f"p95={pct(res_all,95):+.6f}ms p99={pct(res_all,99):+.6f}ms max={max(res_all):+.6f}ms")
    print(f"  drift first-decile->last-decile = {(inter_last-inter_first)/10000.0:+.6f}ms")
    return {"field": name, "n": n, "scale": scale, "intercept": inter,
            "hold_median_ms": st.median(res_hold), "hold_p95_ms": pct(res_hold, 95),
            "hold_p99_ms": pct(res_hold, 99), "hold_max_ms": max(res_hold),
            "all_p99_ms": pct(res_all, 99), "all_max_ms": max(res_all),
            "drift_ms": (inter_last - inter_first) / 10000.0}


def fit_scale():
    """Unconstrained OLS on StartTime for events where Start==End (instant markers)."""
    xs = [(r["start"], r["ft"]) for r in pairs if r["start"] > 0 and r["end"] == r["start"]]
    n = len(xs)
    if n < 2:
        return None
    mx = sum(x for x, _ in xs) / n
    my = sum(y for _, y in xs) / n
    num = sum((x - mx) * (y - my) for x, y in xs)
    den = sum((x - mx) ** 2 for x, _ in xs)
    return num / den, n


res = {}
res["start_scale1"] = analyse("StartTime", "start", 1.0)
res["end_scale1"] = analyse("EndTime", "end", 1.0)
s = fit_scale()
print("\nunconstrained OLS scale on instant markers:", s)
Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/reports/qpc-regression.json").write_text(
    json.dumps({"regressions": res, "ols_scale": s}, indent=1), encoding="utf-8")

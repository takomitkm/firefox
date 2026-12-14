#!/usr/bin/env python3
"""Canonical QPC-native B1 join. No Unix-time conversion in the join.

marker_qpc = profile_start_qpc + marker_rel_ms * PERF_FREQ/1000
event_qpc  = event_filetime - QPC_TO_FILETIME_INTERCEPT

Uses cached raw arrays (b1-matched-tx.json) + transaction markers (b1-matched-final.json).
Outputs b1-qpc-native.json with old/provisional/validated counts and sensitivity.
Read-only on originals.
"""
from pathlib import Path
import datetime as dt
import json
import statistics as st

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/reports")
FREQ = 10_000_000
SCALE = FREQ / 1000.0  # 10,000 QPC ticks per marker ms
# from EndTime train/holdout regression, literal +07:59 ISO FILETIME
INTERCEPT = 134414993306654240
RX_T = __import__("re").compile(r'<TimeCreated[^>]*SystemTime="([^"]*)"')


def iso_filetime(s):
    """Literal ISO parse -> 100ns FILETIME (intercept domain)."""
    d = dt.datetime.fromisoformat(s)
    return int(d.timestamp() * 10_000_000) + 11644473600 * 10_000_000


def event_qpc(iso):
    return iso_filetime(iso) - INTERCEPT


TX = json.loads((WS / "b1-matched-final.json").read_text(encoding="utf-8"))
RAW = json.loads((WS / "b1-matched-tx.json").read_text(encoding="utf-8"))
OLDPROC = json.loads((WS / "b1-clock-recalibrated.json").read_text(encoding="utf-8"))
OLDW = json.loads((WS / "b1-matched-windowed.json").read_text(encoding="utf-8"))


def pct(xs, p):
    s = sorted(xs)
    return s[min(len(s) - 1, int(len(s) * p / 100))] if s else 0


out = {}
for tag in ("b1-warm-r1", "b1-warm-r2", "b1-warm-r3"):
    prof_qpc = int(RAW[tag]["qpc"])
    ptid = RAW[tag]["ptid"]
    csw = [(event_qpc(x["t"]), x["old"], x["new"], x["wr"], x["state"]) for x in RAW[tag]["csw"]]
    ready = [event_qpc(t) for t in RAW[tag]["ready"]]
    hf = [(event_qpc(t), v.get("fo", ""), v.get("path", "")) for t, v in RAW[tag]["hf"].items()]
    oldw = {r["seq"]: r for r in OLDW[tag]}
    rows = []
    for tx in TX[tag]["transactions"]:
        t2 = prof_qpc + tx["t2"] * SCALE
        t4 = prof_qpc + tx["t4"] * SCALE
        t8 = prof_qpc + (tx["t8"] if tx["t8"] else tx["t4"]) * SCALE
        # boundary sensitivity: shift both edges by +/- delta ticks
        sens = {}
        for delta_ms in (0, 0.01, 0.1, 0.1888, 0.2, 1.0):
            d = delta_ms * SCALE
            win = [x for x in csw if (t2 - d) <= x[0] <= (t4 + d)]
            sens[str(delta_ms)] = sum(1 for x in win if x[1] == ptid)
        dwin = [x for x in csw if t2 <= x[0] <= t4]
        hwin = [x for x in csw if t4 <= x[0] <= t8]
        hfwin = [x for x in hf if t2 <= x[0] <= t8]
        # pair OUT->next IN within dispatch
        outs = sorted(x[0] for x in dwin if x[1] == ptid)
        ins = sorted(x[0] for x in dwin if x[2] == ptid)
        paired = []
        for o in outs:
            nxt = next((i for i in ins if i >= o), None)
            if nxt is not None:
                paired.append((nxt - o) / SCALE)
        prov = next((r for r in OLDPROC[tag]["transactions"] if r["seq"] == tx["seq"]), {})
        old = oldw.get(tx["seq"], {})
        rows.append({
            "seq": tx["seq"], "type": tx["type"],
            "t2_qpc": int(t2), "t4_qpc": int(t4), "t8_qpc": int(t8),
            "dispatch_ms": tx["dispatch_ms"], "handler_ms": tx["handler_ms"],
            "validated_csw_out_dispatch": sum(1 for x in dwin if x[1] == ptid),
            "validated_csw_in_dispatch": sum(1 for x in dwin if x[2] == ptid),
            "validated_csw_out_handler": sum(1 for x in hwin if x[1] == ptid),
            "old_csw_out_dispatch": old.get("csw_out_in_dispatch"),
            "provisional_csw_out_dispatch": prov.get("new_csw_out_dispatch"),
            "sensitivity_out_dispatch": sens,
            "paired_out_in_count": len(paired),
            "paired_durations_ms_p50": round(st.median(paired), 4) if paired else None,
            "paired_durations_ms_p95": round(pct(paired, 95), 4) if paired else None,
            "ready_in_dispatch": sum(1 for r in ready if t2 <= r <= t4),
            "hardfault_count": len(hfwin),
            "hardfault_fileobjects": [x[1] for x in hfwin],
            "hardfault_font_attributed": sum(1 for x in hfwin if x[2] and ("ont" in x[2].lower() or ".ttf" in x[2].lower() or ".otf" in x[2].lower())),
        })
    out[tag] = {
        "profile_start_qpc": prof_qpc, "ptid": ptid,
        "csw_total": len(csw), "ready_total": len(ready), "hf_total": len(hf),
        "transactions": rows,
    }
    print(f"{tag}: qpc={prof_qpc} txs={len(rows)}")
    for r in sorted(rows, key=lambda x: -x["dispatch_ms"])[:3]:
        print(f"  seq={r['seq']:>4} disp={r['dispatch_ms']:.4f}ms "
              f"old={r['old_csw_out_dispatch']} prov={r['provisional_csw_out_dispatch']} "
              f"qpc={r['validated_csw_out_dispatch']} sens0.1={r['sensitivity_out_dispatch']['0.1']} "
              f"sens1={r['sensitivity_out_dispatch']['1.0']} paired={r['paired_out_in_count']}")
out["_meta"] = {
    "perf_freq": FREQ, "scale_ticks_per_ms": SCALE,
    "qpc_to_filetime_intercept_literal_iso": INTERCEPT,
    "bias_corrected_intercept": INTERCEPT - 600_000_000,
    "calibration_holdout_p99_ms": 0.0064, "calibration_holdout_max_ms": 0.1888,
    "join_uncertainty_ms": 0.1888,
    "note": "Old and provisional counts preserved; direct QPC-domain join, no Unix conversion.",
}
dst = WS / "b1-qpc-native.json"
dst.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
print("wrote", dst, dst.stat().st_size)

#!/usr/bin/env python3
"""Fast strict recalibration from cached raw arrays (no 20 GB XML scan).

Sources: reports/b1-matched-tx.json (csw/ready/hf), b1-matched-final.json (tx),
b1-matched-windowed.json (old window counts). Read-only; writes new file.
"""
from pathlib import Path
import datetime as dt
import json

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
OFFSET = 134414992706654241  # QPC ticks -> FILETIME; +08:00 ISO interpretation
EPOCH_MS = 11644473600 * 1000
TX = json.loads((WS / "reports/b1-matched-final.json").read_text(encoding="utf-8"))
RAW = json.loads((WS / "reports/b1-matched-tx.json").read_text(encoding="utf-8"))
OLDW = json.loads((WS / "reports/b1-matched-windowed.json").read_text(encoding="utf-8"))


def wall_ms(iso):
    return dt.datetime.fromisoformat(iso.replace("+07:59", "+08:00")).timestamp() * 1000.0


def main():
    out = {}
    for tag in ("b1-warm-r1", "b1-warm-r2", "b1-warm-r3"):
        meta_start = TX[tag]["prof_start"]
        qpc = RAW[tag]["qpc"]
        qpc_wall = (OFFSET + qpc) / 10000.0 - EPOCH_MS
        ptid = RAW[tag]["ptid"]
        csw = [(wall_ms(x["t"]), x["old"], x["new"], x["wr"]) for x in RAW[tag]["csw"]]
        ready = [wall_ms(t) for t in RAW[tag]["ready"]]
        hf = [(wall_ms(t), v.get("path", "")) for t, v in RAW[tag]["hf"].items()]
        oldw = {r["seq"]: r for r in OLDW[tag]}
        rows = []
        for tx in TX[tag]["transactions"]:
            t2 = qpc_wall + tx["t2"]
            t4 = qpc_wall + tx["t4"]
            t8 = qpc_wall + (tx["t8"] if tx["t8"] else tx["t4"])
            dwin = [x for x in csw if t2 <= x[0] <= t4]
            hwin = [x for x in csw if t4 <= x[0] <= t8]
            hfwin = [(t, p) for t, p in hf if t2 <= t <= t8]
            rdw = [t for t in ready if t2 <= t <= t4]
            old = oldw.get(tx["seq"], {})
            rows.append({
                "seq": tx["seq"], "type": tx["type"],
                "dispatch_ms": tx["dispatch_ms"], "handler_ms": tx["handler_ms"],
                "t2_unix_ms": t2, "t4_unix_ms": t4, "t8_unix_ms": t8,
                "new_csw_out_dispatch": sum(1 for x in dwin if x[1] == ptid),
                "new_csw_in_dispatch": sum(1 for x in dwin if x[2] == ptid),
                "new_csw_out_handler": sum(1 for x in hwin if x[1] == ptid),
                "new_csw_in_handler": sum(1 for x in hwin if x[2] == ptid),
                "new_ready_in_dispatch": len(rdw),
                "new_hardfaults_in_window": len(hfwin),
                "new_font_hardfaults_in_window": sum(1 for _, p in hfwin if p and ("ont" in p.lower() or ".ttf" in p.lower() or ".otf" in p.lower())),
                "new_hardfault_paths_resolved": sum(1 for _, p in hfwin if p),
                "hf_path_note": "FileObject present but FileRundown->FileName unresolved for ALL parent HardFault rows; Font attribution NOT VERIFIED",
                "old_csw_out_dispatch": old.get("csw_out_in_dispatch"),
                "old_csw_in_dispatch": old.get("csw_in_dispatch"),
                "old_csw_out_handler": old.get("csw_out_in_handler"),
                "old_font_hardfaults": len(old.get("font_hardfaults", [])),
                "old_abs_t2": old.get("abs_t2"),
            })
        out[tag] = {
            "meta_start_unix_ms": meta_start, "meta_qpc": qpc,
            "qpc_wall_unix_ms": qpc_wall,
            "anchor_residual_ms": qpc_wall - meta_start,
            "ptid": ptid, "csw_total": len(csw),
            "ready_total": len(ready), "hf_total": len(hf),
            "transactions": rows,
        }
        print(f"{tag}: residual={qpc_wall-meta_start:+.3f}ms csw={len(csw)} "
              f"hfw_max={max((r['new_hardfaults_in_window'] for r in rows), default=0)}")
        for r in sorted(rows, key=lambda x: -x["dispatch_ms"])[:3]:
            print(f"  seq={r['seq']:>4} disp={r['dispatch_ms']:>8.4f} "
                  f"new_out={r['new_csw_out_dispatch']:>3} old_out={r['old_csw_out_dispatch']} "
                  f"new_hf={r['new_hardfaults_in_window']:>2} old_hf={r['old_font_hardfaults']}")
    out["_meta"] = {
        "qpc_to_filetime_offset_ticks": OFFSET,
        "offset_fit_spread_ms": 0.1007,
        "profile_anchor_residual_max_ms": max(v["anchor_residual_ms"] for k, v in out.items() if k.startswith("b1-")),
        "acceptable_uncertainty_target_ms": 1.0,
        "bridge_verdict": "NOT VERIFIED: profile<->ETW residual 2-7 ms > 1 ms target",
        "note": "Old final/windowed outputs preserved; this is a recalculation, not a replacement.",
        "source": "cached reports/b1-matched-tx.json raw arrays; no XML rescan",
    }
    dst = WS / "reports" / "b1-clock-recalibrated.json"
    dst.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote", dst, dst.stat().st_size)


if __name__ == "__main__":
    main()

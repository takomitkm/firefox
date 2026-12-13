#!/usr/bin/env python3
"""Reconcile 292 content-process font-init samples against AddFamily vs FindFont call paths.

Corrected stack walker (leaf -> root), full symbolization via phaseA-parent-symbols.json.
Read-only analysis of profile-cold_live_1.json. Writes JSON evidence to analysis/ only.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

PROFILE = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")
SYMBOLS = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-parent-symbols.json")
CHAINS = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/live-init-chains.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/reconciliation-evidence.json")

TX_INTERVALS = [
    (1, 154.8063, 161.5139),
    (2, 429.9028, 430.2758),
    (3, 470.0783, 667.4346),
    (4, 718.4784, 782.6493),
    (5, 782.6621, 782.8723),
    (6, 782.8742, 808.1012),
]

FUNC_PATTERNS = {
    "AddFamilyToFontList": re.compile(r"AddFamilyToFontList"),
    "FindFontForChar": re.compile(r"FindFontForChar"),
    "SearchAllFontsForChar": re.compile(r"SearchAllFontsForChar"),
    "FindFallbackFaceForChar": re.compile(r"FindFallbackFaceForChar"),
    "InitializeFamily": re.compile(r"InitializeFamily"),
    "LoadCmaps": re.compile(r"LoadCmaps"),
    "ReadCMAP": re.compile(r"ReadCMAP"),
    "ComputeRanges": re.compile(r"ComputeRanges"),
    "Msg_InitializeFamily": re.compile(r"Msg_InitializeFamily"),
    "EnsureFontList": re.compile(r"EnsureFontList"),
    "GetFirstValidFont": re.compile(r"GetFirstValidFont"),
}


def load_json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def which_tx(time: float) -> int | None:
    for idx, start, end in TX_INTERVALS:
        if start <= time <= end:
            return idx
    return None


def main() -> None:
    prof = load_json(PROFILE)
    syms = load_json(SYMBOLS)
    chains_doc = load_json(CHAINS)

    proc = prof["processes"][6]
    thread = proc["threads"][0]
    st = thread["stringTable"]
    ft = thread["frameTable"]["data"]
    stab = thread["stackTable"]["data"]
    fs = thread["frameTable"]["schema"]
    ss = thread["stackTable"]["schema"]
    samples = thread["samples"]["data"]
    samp_schema = thread["samples"]["schema"]
    si_stack, si_time, si_cpu = samp_schema["stack"], samp_schema["time"], samp_schema.get("threadCPUDelta", 4)

    def walk(stack_idx: int | None) -> list[tuple[int, int, str, str | None]]:
        """Return list of (stack_row, frame_idx, location, symbol) leaf->root."""
        chain: list[tuple[int, int, str, str | None]] = []
        cur = stack_idx
        seen: set[int] = set()
        while cur is not None and cur not in seen and 0 <= cur < len(stab):
            seen.add(cur)
            frame_idx = stab[cur][ss["frame"]]
            f = ft[frame_idx]
            loc = st[f[fs["location"]]] if isinstance(f[fs["location"]], int) and 0 <= f[fs["location"]] < len(st) else str(f[fs["location"]])
            sym = syms.get(str(loc), None) if isinstance(loc, str) else None
            chain.append((cur, frame_idx, loc, sym))
            cur = stab[cur][ss["prefix"]]
        return chain

    def cats_of(sym: str | None) -> list[str]:
        if not sym:
            return []
        return [name for name, pat in FUNC_PATTERNS.items() if pat.search(sym)]

    # ---- enumerate all content samples and classify ----
    all_rows: list[dict] = []
    for sidx, s in enumerate(samples):
        t = s[si_time]
        chain = walk(s[si_stack])
        sym_list = [
            {"stack_row": r, "frame_idx": fi, "loc": loc, "sym": (sym or "")[:300], "cats": cats_of(sym)}
            for r, fi, loc, sym in chain
        ]
        # gather all categories across the chain
        all_cats: list[str] = []
        for r, fi, loc, sym in chain:
            all_cats.extend(cats_of(sym))
        cat_counts = Counter(all_cats)
        # caller directly above the InitializeFamily/IPC frames (leaf-first, so search after the IPC frames)
        # chain is leaf->root; find index of frames containing InitializeFamily symbol or literal Msg_InitializeFamily
        ipc_positions = [
            i for i, (r, fi, loc, sym) in enumerate(chain)
            if (sym and "InitializeFamily" in sym) or (isinstance(loc, str) and "Msg_InitializeFamily" in loc)
        ]
        caller_above = None
        if ipc_positions:
            # the caller is the next frame toward root (i+1) that is not itself IPC
            i = ipc_positions[0]
            j = i + 1
            while j < len(chain):
                r2, fi2, loc2, sym2 = chain[j]
                if not (sym2 and "InitializeFamily" in sym2) and not (isinstance(loc2, str) and "Msg_InitializeFamily" in loc2):
                    caller_above = {"loc": loc2, "sym": (sym2 or "")[:300]}
                    break
                j += 1
        tx = which_tx(t)
        all_rows.append({
            "sample_index": sidx,
            "time": t,
            "cpu_ns": s[si_cpu] if len(s) > si_cpu else None,
            "stack_idx": s[si_stack],
            "tx": tx,
            "cat_counts": dict(cat_counts),
            "ipc_positions": ipc_positions,
            "caller_above_ipc": caller_above,
            "chain": sym_list,
        })

    # ---- the 292: samples in the six intervals ----
    tx_rows: dict[int, list[dict]] = defaultdict(list)
    for r in all_rows:
        if r["tx"] is not None:
            tx_rows[r["tx"]].append(r)

    print("=== Per-TX classification (292 = all content GeckoMain samples inside the 6 intervals) ===")
    total = 0
    for tx in range(1, 7):
        arr = tx_rows[tx]
        n = len(arr)
        total += n
        with_add = sum(1 for r in arr if r["cat_counts"].get("AddFamilyToFontList"))
        with_find = sum(1 for r in arr if r["cat_counts"].get("FindFontForChar"))
        with_search = sum(1 for r in arr if r["cat_counts"].get("SearchAllFontsForChar"))
        with_ipc = sum(1 for r in arr if r["ipc_positions"])
        callers = Counter()
        for r in arr:
            if r["caller_above_ipc"]:
                sym = r["caller_above_ipc"]["sym"]
                key = sym.split("(")[0] if sym else r["caller_above_ipc"]["loc"]
                callers[key] += 1
        print(f"TX{tx}: n={n:3d} addfamily={with_add:3d} findfont={with_find:3d} searchall={with_search:3d} ipc={with_ipc:3d}")
        for k, c in callers.most_common(5):
            print(f"    caller_above_ipc {c:3d} x {k}")
    print(f"TOTAL in intervals: {total}")

    # ---- the 20 explicitly listed sample_times in live-init-chains.json ----
    print("\n=== The 20 sample_times listed in live-init-chains.json ===")
    listed = chains_doc["sample_times"]
    for lt in listed:
        tgt = lt["time"]
        best = min(all_rows, key=lambda r: abs(r["time"] - tgt))
        match = "EXACT" if abs(best["time"] - tgt) < 0.001 else f"DIFF={best['time']-tgt:.6f}"
        print(f"  time={tgt:.4f} cpu={lt['cpu_ns']} -> sample[{best['sample_index']}] time={best['time']:.4f} stack={best['stack_idx']} tx={best['tx']} add={best['cat_counts'].get('AddFamilyToFontList',0)} find={best['cat_counts'].get('FindFontForChar',0)} search={best['cat_counts'].get('SearchAllFontsForChar',0)} {match}")
        if best["caller_above_ipc"]:
            print(f"       caller_above_ipc: {best['caller_above_ipc']['sym']}")

    # ---- summary JSON ----
    summary = {
        "profile": str(PROFILE),
        "content_proc_index": 6,
        "content_pid": thread.get("pid"),
        "content_tid": thread.get("tid"),
        "content_processName": thread.get("processName"),
        "total_samples": len(samples),
        "total_in_6_intervals": total,
        "per_tx": {f"tx{k}": {
            "n": len(v),
            "with_AddFamilyToFontList": sum(1 for r in v if r["cat_counts"].get("AddFamilyToFontList")),
            "with_FindFontForChar": sum(1 for r in v if r["cat_counts"].get("FindFontForChar")),
            "with_SearchAllFontsForChar": sum(1 for r in v if r["cat_counts"].get("SearchAllFontsForChar")),
            "with_InitializeFamily_frame": sum(1 for r in v if r["ipc_positions"]),
            "caller_above_ipc": dict(Counter(
                (r["caller_above_ipc"]["sym"] or "?").split("(")[0] for r in v if r["caller_above_ipc"]
            )),
        } for k, v in tx_rows.items()},
        "listed_sample_times": [
            {"time": lt["time"], "cpu_ns": lt["cpu_ns"],
             "best_sample": min(all_rows, key=lambda r: abs(r["time"] - lt["time"]))["sample_index"],
             "best_time": min(all_rows, key=lambda r: abs(r["time"] - lt["time"]))["time"]}
            for lt in listed
        ],
        "rows": all_rows,
    }
    OUT.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
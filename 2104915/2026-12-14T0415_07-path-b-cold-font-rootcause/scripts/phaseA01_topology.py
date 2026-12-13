#!/usr/bin/env python3
"""Phase A step 1: exact IPC intervals + profile topology for GHA cold_live profiles."""
import json
import sys
from pathlib import Path

BASE = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live")
MARKER = "PContent::Msg_InitializeFamily"


def col_rows(c):
    if isinstance(c, dict) and "data" in c:
        return c["schema"], c["data"]
    return c, c  # unlikely


def main():
    for name in ("profile-cold_live_1.json", "profile-cold_live_2.json", "profile-cold_live_3.json"):
        path = BASE / name
        prof = json.loads(path.read_text(encoding="utf-8"))
        print(f"\n===== {name}  processes={len(prof['processes'])} =====")
        for pi, p in enumerate(prof["processes"]):
            info = p.get("info", {})
            pid = info.get("pid") or (p["threads"][0].get("pid") if p.get("threads") else None)
            ptype = info.get("processType") or (p["threads"][0].get("processType") if p.get("threads") else "?")
            nthreads = len(p.get("threads", []))
            nsamples = sum(len(t.get("samples", {}).get("data", [])) if isinstance(t.get("samples"), dict) else 0 for t in p.get("threads", []))
            print(f"  proc{pi} pid={pid} type={ptype} threads={nthreads} samples={nsamples}")
        # Find all InitializeFamily markers across all threads
        print("  --- InitializeFamily markers (all threads) ---")
        found = []
        for pi, p in enumerate(prof["processes"]):
            for ti, t in enumerate(p.get("threads", [])):
                strings = t.get("stringTable", [])
                mk = t.get("markers")
                if not isinstance(mk, dict) or "data" not in mk:
                    continue
                mks = mk["schema"]
                n_i = mks.get("name", 0)
                s_i = mks.get("startTime", 1)
                e_i = mks.get("endTime", 2)
                ph_i = mks.get("phase", 3)
                for row in mk["data"]:
                    if not isinstance(row, list) or len(row) <= e_i:
                        continue
                    ni = row[n_i]
                    nm = strings[ni] if isinstance(ni, int) and 0 <= ni < len(strings) else str(ni)
                    if MARKER not in nm:
                        continue
                    s, e = row[s_i], row[e_i]
                    ph = row[ph_i] if len(row) > ph_i else None
                    found.append((s, e, pi, ti, t.get("pid"), nm, ph, t.get("name")))
        found.sort(key=lambda x: (x[0] if isinstance(x[0], (int, float)) else 0))
        for s, e, pi, ti, tid, nm, ph, tname in found:
            dur = (e - s) if isinstance(e, (int, float)) and isinstance(s, (int, float)) else None
            print(f"    proc{pi}/t{ti} tid={tid} tname={tname!r} {s:.3f}-{e:.3f} dur={dur:.3f}ms phase={ph} name={nm!r}")


if __name__ == "__main__":
    main()

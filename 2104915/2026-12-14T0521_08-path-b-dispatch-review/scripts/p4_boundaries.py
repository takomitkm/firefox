#!/usr/bin/env python3
"""P4: boundary analysis — when did the occupying LoadCmapsRunnable start, and which IPC markers align?"""
import json
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")
TIMELINE = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation/analysis/p2-dispatch-timeline.json")
SYMS = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-parent-symbols.json")


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    syms = json.loads(SYMS.read_text(encoding="utf-8"))
    timeline = json.loads(TIMELINE.read_text(encoding="utf-8"))
    parent = next(t for t in d["threads"] if t.get("name") == "GeckoMain" and t.get("processType") == "default")
    libs = sorted(((l["start"], l["end"], l["name"]) for l in d["libs"]), key=lambda x: x[0])

    def lname(addr):
        for st, en, n in libs:
            if st <= addr < en:
                return n, addr - st
        return None, 0

    ft_s, ft_d = col(parent["frameTable"])
    st_s, st_d = col(parent["stackTable"])
    loc_i, impl_i = ft_s.get("location", 0), ft_s.get("implementation", 3)
    st = parent["stringTable"]

    def s(i):
        return st[i] if isinstance(i, int) and 0 <= i < len(st) else i

    def names(si, limit=80):
        out, seen = [], set()
        while isinstance(si, int) and 0 <= si < len(st_d) and si not in seen and len(out) < limit:
            seen.add(si)
            row = st_d[si]
            fi = row[st_s.get("frame", 1)]
            fr = ft_d[fi]
            impl = fr[impl_i] if impl_i < len(fr) else None
            loc = s(fr[loc_i]) if loc_i < len(fr) else None
            if impl is not None:
                out.append("JS:" + str(loc))
            elif isinstance(loc, str) and loc.startswith("0x"):
                a = int(loc, 16)
                lib, off = lname(a)
                out.append(syms.get(loc, f"{lib}+{off:#x}" if lib else loc))
            else:
                out.append(str(loc))
            si = row[st_s.get("prefix", 0)]
        return out

    sam_s, sam_d = col(parent["samples"])
    time_i, stack_i = sam_s.get("time", 1), sam_s.get("stack", 0)

    def is_loadcmaps(r):
        return "LoadCmapsRunnable::Run()" in " | ".join(names(r[stack_i], 80))

    print("=== first/last LoadCmapsRunnable samples per 10ms bin, parent clock ===")
    bins = {}
    for r in sam_d:
        if not isinstance(r, list) or len(r) <= time_i:
            continue
        tm = r[time_i]
        if not isinstance(tm, (int, float)) or not (1500 <= tm <= 1905):
            continue
        k = int(tm // 10) * 10
        b = bins.setdefault(k, [0, 0])
        b[0] += 1
        if is_loadcmaps(r):
            b[1] += 1
    for k in sorted(bins):
        n, lc = bins[k]
        if k < 1520 or k > 1900:
            continue
        print(f"  {k:4d}: samples={n:3d} loadcmaps={lc:3d}")

    print("\n=== parent IPC markers for InitializeFamily, chronological (parent clock) ===")
    m = parent["markers"]
    schm = m["schema"]
    n_i, d_i = schm.get("name", 0), schm.get("data", 5)
    for r in m["data"]:
        if not isinstance(r, list):
            continue
        if s(r[n_i]) != "IPC":
            continue
        data = r[d_i] if d_i < len(r) else None
        if not isinstance(data, dict):
            continue
        if "InitializeFamily" not in str(data.get("messageType")):
            continue
        print(f"  {data['startTime']:9.4f} seq={data.get('messageSeqno'):4d} {data.get('direction'):9s} {data.get('phase'):14s} side={data.get('side')}")

    print("\n=== content-side known intervals (child clock) and offset to parent endpoint ===")
    for rec in timeline["transactions"]:
        if rec.get("parent_dispatch_T4") is not None:
            print(f"  tx{rec['tx']}: content[{rec['content_start']:.3f},{rec['content_end']:.3f}] parent_T4={rec['parent_dispatch_T4']:.3f} offset(T4-content_start)={rec['parent_dispatch_T4']-rec['content_start']:.3f}")


if __name__ == "__main__":
    main()

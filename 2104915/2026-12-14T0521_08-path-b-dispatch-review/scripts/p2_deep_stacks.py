#!/usr/bin/env python3
"""P2: deep stack dumps for the occupying font task + whole-profile font/JS activity timeline."""
import json
from collections import Counter
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")
SYMS = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-parent-symbols.json")
TIMELINE = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation/analysis/p2-dispatch-timeline.json")


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    syms = json.loads(SYMS.read_text(encoding="utf-8"))
    timeline = json.loads(TIMELINE.read_text(encoding="utf-8"))
    libs = sorted(((l["start"], l["end"], l["name"]) for l in d["libs"]), key=lambda x: x[0])

    def lib_of(addr):
        for st, en, name in libs:
            if st <= addr < en:
                return name, addr - st
        return None, 0

    parent = next(t for t in d["threads"] if t.get("name") == "GeckoMain" and t.get("processType") == "default")
    ft_s, ft_d = col(parent["frameTable"])
    st_s, st_d = col(parent["stackTable"])
    loc_i, impl_i = ft_s.get("location", 0), ft_s.get("implementation", 3)
    strings = parent["stringTable"]

    def s(i):
        return strings[i] if isinstance(i, int) and 0 <= i < len(strings) else i

    def deep(si, limit=50):
        out, seen = [], set()
        while isinstance(si, int) and 0 <= si < len(st_d) and si not in seen and len(out) < limit:
            seen.add(si)
            row = st_d[si]
            fi = row[st_s.get("frame", 1)]
            frow = ft_d[fi]
            impl = frow[impl_i] if impl_i < len(frow) else None
            loc = s(frow[loc_i]) if loc_i < len(frow) else None
            if impl is not None:
                out.append("JS:" + str(loc))
            elif isinstance(loc, str) and loc.startswith("0x"):
                addr = int(loc, 16)
                lib, off = lib_of(addr)
                if lib == "xul.dll":
                    out.append(syms.get(loc, f"xul.dll+{off:#x}"))
                elif lib:
                    out.append(f"{lib}+{off:#x}")
                else:
                    out.append(f"??+{loc}")
            else:
                out.append(str(loc))
            si = row[st_s.get("prefix", 0)]
        return out

    sam_s, sam_d = col(parent["samples"])
    time_i, stack_i, cpu_i = sam_s.get("time", 1), sam_s.get("stack", 0), sam_s.get("threadCPUDelta")

    picks = []
    for rec in timeline["transactions"]:
        if rec.get("parent_transferEnd_T2") is None:
            continue
        picks.append((f"tx{rec['tx']}_dispatch", rec["parent_transferEnd_T2"], rec["parent_dispatch_T4"]))
        picks.append((f"tx{rec['tx']}_handler", rec["parent_dispatch_T4"], rec["parent_reply_T8"]))

    print("=== deep stacks (3 samples per non-trivial window) ===")
    for label, a, b in picks:
        rows = [r for r in sam_d if isinstance(r, list) and len(r) > time_i and isinstance(r[time_i], (int, float)) and a <= r[time_i] <= b]
        if not rows:
            continue
        print(f"\n--- {label} [{a:.2f},{b:.2f}] {len(rows)} samples ---")
        step = max(1, len(rows) // 3)
        for r in rows[::step][:3]:
            fr = deep(r[stack_i], 45)
            print(f"  t={r[time_i]:.3f} cpu={r[cpu_i] if cpu_i is not None and cpu_i < len(r) else None}")
            for i, f in enumerate(fr):
                print(f"     {i:2d} {f[:150]}")

    # whole-profile: frames containing key callers
    print("\n=== samples whose stacks contain specific caller symbols (parent GeckoMain) ===")
    keywords = ["LoadCmapsRunnable", "StartCmapLoading", "SetupFamilyCharMap", "SetCharacterMap",
                "GetFacesInitDataForFamily", "InitializeFamily", "RecvInitializeFamily", "ReadCMAP", "CreateFontFace"]
    hits = {k: [] for k in keywords}
    for r in sam_d:
        if not isinstance(r, list) or len(r) <= time_i or not isinstance(r[time_i], (int, float)):
            continue
        fr = deep(r[stack_i], 60)
        text = " | ".join(fr)
        for k in keywords:
            if k in text:
                hits[k].append(r[time_i])
    for k, times in hits.items():
        if times:
            print(f"  {k}: {len(times)} samples, first={min(times):.2f} last={max(times):.2f}")
        else:
            print(f"  {k}: 0")

    # activity timeline 1200-1960 in 10ms bins: font / js / other
    print("\n=== parent activity bins (parent clock, 10 ms) 1200-1960 ===")
    bins = {}
    for r in sam_d:
        if not isinstance(r, list) or len(r) <= time_i:
            continue
        tm = r[time_i]
        if not isinstance(tm, (int, float)) or not (1200 <= tm <= 1960):
            continue
        key = int(tm // 10) * 10
        fr = deep(r[stack_i], 60)
        text = " | ".join(fr)
        b = bins.setdefault(key, {"samples": 0, "font": 0, "js": 0, "cpu_ms": 0.0})
        b["samples"] += 1
        if any(k in text for k in ("CreateFontFace", "ReadCMAP", "CopyFontTable", "gfxPlatformFontList", "gfxDWriteFont", "SharedFontList")):
            b["font"] += 1
        elif "js::" in text or "JS:" in text:
            b["js"] += 1
        if cpu_i is not None and cpu_i < len(r) and isinstance(r[cpu_i], (int, float)) and r[cpu_i] > 0:
            b["cpu_ms"] += r[cpu_i] / 1e6
    for k in sorted(bins):
        b = bins[k]
        mark = ""
        for rec in timeline["transactions"]:
            t2, t4, t8 = rec.get("parent_transferEnd_T2"), rec.get("parent_dispatch_T4"), rec.get("parent_reply_T8")
            if t2 is not None and t2 <= k <= (t8 or t4):
                mark = f"  <-- tx{rec['tx']}"
        print(f" {k:4d} n={b['samples']:3d} font={b['font']:3d} js={b['js']:3d} cpu={b['cpu_ms']:6.2f}{mark}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""P5: quantify DirectWrite stage attribution by leaf module and CPU in aligned windows."""
import json
from collections import Counter, defaultdict
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")
SYMS = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-parent-symbols.json")
TIMELINE = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation/analysis/p2-dispatch-timeline.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/directwrite-stage-quant.json")


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    syms = json.loads(SYMS.read_text(encoding="utf-8"))
    timeline = json.loads(TIMELINE.read_text(encoding="utf-8"))
    libs = sorted(((l["start"], l["end"], l["name"]) for l in d["libs"]), key=lambda x: x[0])

    def lib(ad):
        for st, en, n in libs:
            if st <= ad < en:
                return n
        return "unknown"

    parent = next(t for t in d["threads"] if t.get("name") == "GeckoMain" and t.get("processType") == "default")
    ft_s, ft_d = col(parent["frameTable"])
    st_s, st_d = col(parent["stackTable"])
    loc_i, impl_i = ft_s.get("location", 0), ft_s.get("implementation", 3)
    st = parent["stringTable"]

    def s(i):
        return st[i] if isinstance(i, int) and 0 <= i < len(st) else i

    def frames(si, limit=80):
        out, seen = [], set()
        while isinstance(si, int) and 0 <= si < len(st_d) and si not in seen and len(out) < limit:
            seen.add(si)
            row = st_d[si]
            fi = row[st_s.get("frame", 1)]
            fr = ft_d[fi]
            impl = fr[impl_i] if impl_i < len(fr) else None
            loc = s(fr[loc_i]) if loc_i < len(fr) else None
            if impl is not None:
                out.append(("JS", str(loc)))
            elif isinstance(loc, str) and loc.startswith("0x"):
                ad = int(loc, 16)
                out.append((lib(ad), syms.get(loc, f"+{ad:#x}")))
            else:
                out.append(("xul/other", str(loc)))
            si = row[st_s.get("prefix", 0)]
        return out

    sam_s, sam_d = col(parent["samples"])
    time_i, stack_i, cpu_i = sam_s.get("time", 1), sam_s.get("stack", 0), sam_s.get("threadCPUDelta")
    result = {}
    for rec in timeline["transactions"]:
        t2, t4, t8 = rec["parent_transferEnd_T2"], rec["parent_dispatch_T4"], rec["parent_reply_T8"]
        for label, (a, b) in (("dispatch", (t2, t4)), ("handler", (t4, t8))):
            if a is None or b is None or b <= a:
                continue
            rows = [r for r in sam_d if isinstance(r, list) and len(r) > time_i and isinstance(r[time_i], (int, float)) and a <= r[time_i] <= b]
            if not rows:
                continue
            stages = Counter()
            cpuby = defaultdict(float)
            for r in rows:
                fr = frames(r[stack_i])
                leafmod, leafname = fr[0] if fr else ("?", "?")
                text = " | ".join(x[1] for x in fr)
                if "CreateFontFace" in text:
                    stage = "CreateFontFace"
                elif "CopyFontTable" in text or "GetFontTableInternal" in text:
                    stage = "CopyFontTable/GetFontTableInternal"
                elif "ReadCMAP" in text:
                    stage = "ReadCMAP-other"
                elif "LoadCmapsRunnable" in text:
                    stage = "LoadCmapsRunnable-other"
                else:
                    stage = "other"
                stages[(stage, leafmod)] += 1
                if cpu_i is not None and cpu_i < len(r) and isinstance(r[cpu_i], (int, float)) and r[cpu_i] > 0:
                    cpuby[(stage, leafmod)] += r[cpu_i] / 1e6
            key = f"tx{rec['tx']}_{label}"
            result[key] = {
                "window": [a, b], "samples": len(rows),
                "stage_by_leaf": [{"stage": k[0], "leaf_module": k[1], "samples": v, "cpu_ms": cpuby[k]} for k, v in stages.most_common(20)],
            }
            print(f"\n{key} [{a:.2f},{b:.2f}] samples={len(rows)}")
            for k, v in stages.most_common(10):
                print(f"  {v:4d} {k[0]:32s} leaf={k[1]:12s} cpu={cpuby[k]:7.3f} ms")
    OUT.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()

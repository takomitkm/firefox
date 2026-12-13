#!/usr/bin/env python3
"""Phase A: extract content-process sample stacks at the six IPC marker timestamps."""
import json
from pathlib import Path

BASE = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live")
SYMS = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-parent-symbols.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-content-caller-stacks.json")


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def frames(t, si, syms, limit=60):
    ft_s, ft_d = col(t["frameTable"])
    st_s, st_d = col(t["stackTable"])
    strings = t["stringTable"]
    out = []
    seen = set()
    while isinstance(si, int) and 0 <= si < len(st_d) and si not in seen and len(out) < limit:
        seen.add(si)
        row = st_d[si]
        fi = row[st_s.get("frame", 1)]
        loc = ft_d[fi][ft_s.get("location", 0)]
        raw = strings[loc] if isinstance(loc, int) else str(loc)
        out.append(syms.get(raw, raw) if isinstance(raw, str) else raw)
        si = row[st_s.get("prefix", 0)]
    return out


def main():
    syms = json.loads(SYMS.read_text(encoding="utf-8"))
    prof = json.loads((BASE / "profile-cold_live_1.json").read_text(encoding="utf-8"))
    for pi, p in enumerate(prof["processes"]):
        for ti, t in enumerate(p["threads"]):
            m = t.get("markers")
            if not isinstance(m, dict) or "data" not in m:
                continue
            has = any("InitializeFamily" in (t["stringTable"][r[m["schema"]["name"]]] if isinstance(r[m["schema"]["name"]], int) else "") for r in m["data"] if isinstance(r, list))
            if not has:
                continue
            s_i, e_i, n_i, ph_i = m["schema"]["startTime"], m["schema"]["endTime"], m["schema"]["name"], m["schema"]["phase"]
            ss, es = [], []
            for r in m["data"]:
                if not isinstance(r, list) or len(r) <= ph_i:
                    continue
                nm = t["stringTable"][r[n_i]] if isinstance(r[n_i], int) else str(r[n_i])
                if nm != "PContent::Msg_InitializeFamily":
                    continue
                ts = r[s_i] if r[ph_i] == 2 else r[e_i] if r[ph_i] == 3 else None
                (ss if r[ph_i] == 2 else es).append(ts)
            intervals = [(ss[i], es[i]) for i in range(min(len(ss), len(es)))]
            sam = t.get("samples")
            if not isinstance(sam, dict) or "data" not in sam:
                continue
            t_i = sam["schema"].get("time", 1)
            s_i2 = sam["schema"].get("stack", 0)
            cpu_i = sam["schema"].get("threadCPUDelta")
            result = {}
            for idx, (s, e) in enumerate(intervals, 1):
                # samples whose time is within [s-1, e+1]
                near = [r for r in sam["data"] if isinstance(r, list) and len(r) > t_i and isinstance(r[t_i], (int, float)) and s - 1 <= r[t_i] <= e + 1]
                stacks = []
                for r in near[:60]:
                    names = frames(t, r[s_i2], syms)
                    if any("InitializeFamily" in n for n in names):
                        stacks.append({"time": r[t_i], "cpu_ns": r[cpu_i] if cpu_i is not None and cpu_i < len(r) else None,
                                       "stack": names[:25]})
                result[f"tx{idx}"] = {"start": s, "end": e, "samples_with_InitFamily": len(stacks), "examples": stacks[:3]}
            OUT.write_text(json.dumps(result, indent=1), encoding="utf-8")
            for k, v in result.items():
                print(f"{k} {v['start']:.3f}-{v['end']:.3f} content samples with InitializeFamily={v['samples_with_InitFamily']}")
                for ex in v["examples"][:1]:
                    print("   top frames:", [f[:80] for f in ex["stack"][:8]])
            print("wrote", OUT)
            return


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Cross-capture check: LoadCmapsRunnable/ReadCMAP pattern in other archived profiles."""
import json
from collections import Counter
from pathlib import Path

PROFILES = [
    Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json"),
    Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_2.json"),
    Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_3.json"),
    Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-repro/profile-cold_repro_1.json"),
    Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-repro/profile-cold_repro_2.json"),
    Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-repro/profile-cold_repro_3.json"),
]
LOCAL = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/captures/warm")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/cross-capture-loadcmaps.json")


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def count_loadcmaps(prof):
    parent = next((t for t in prof.get("threads", []) if t.get("processType") == "default" and t.get("name") == "GeckoMain"), None)
    if not parent:
        return None
    ft_s, ft_d = col(parent["frameTable"])
    st_s, st_d = col(parent["stackTable"])
    loc_i = ft_s.get("location", 0)
    st = parent["stringTable"]

    def s(i):
        return st[i] if isinstance(i, int) and 0 <= i < len(st) else i

    def frames(si, limit=80):
        out, seen = [], set()
        while isinstance(si, int) and 0 <= si < len(st_d) and si not in seen and len(out) < limit:
            seen.add(si)
            row = st_d[si]
            fi = row[st_s.get("frame", 1)]
            out.append(s(fi_d_loc(fi)) if False else s(ft_d[fi][loc_i]))
            si = row[st_s.get("prefix", 0)]
        return out

    def fi_d_loc(fi):
        return ft_d[fi][loc_i]

    sam = parent["samples"]
    if not isinstance(sam, dict) or "data" not in sam:
        return None
    s_i, t_i = sam["schema"].get("stack", 0), sam["schema"].get("time", 1)
    c = Counter()
    times = []
    for r in sam["data"]:
        if not isinstance(r, list) or len(r) <= t_i:
            continue
        fr = frames(r[s_i])
        text = " | ".join(fr)
        if "LoadCmapsRunnable::Run()" in text:
            c["loadcmaps"] += 1
            times.append(r[t_i])
        if "ReadCMAP" in text:
            c["readcmap"] += 1
        if "CreateFontFace" in text:
            c["createface"] += 1
    return {"samples_by_key": dict(c), "loadcmaps_time_range": [min(times), max(times)] if times else None}


def main() -> None:
    out = {}
    for p in PROFILES:
        if not p.exists():
            continue
        prof = json.loads(p.read_text(encoding="utf-8"))
        r = count_loadcmaps(prof)
        out[p.name] = r
        print(p.name, r)
    for i in (1, 2, 3):
        p = LOCAL / f"profile-local_live_{i}.json"
        if not p.exists():
            continue
        prof = json.loads(p.read_text(encoding="utf-8"))
        r = count_loadcmaps(prof)
        out[p.name] = r
        print(p.name, r)
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()

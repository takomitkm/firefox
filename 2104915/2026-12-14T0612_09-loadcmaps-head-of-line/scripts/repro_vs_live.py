#!/usr/bin/env python3
"""Check content-side caller path in repro (no-JS) vs live captures, and StartCmapLoading traffic."""
import json
from collections import Counter
from pathlib import Path

GHA = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223")
CACHE = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/cross-offset-symbol-cache.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/repro-vs-live-fallback.json")


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def analyze(path, cache):
    prof = json.loads(Path(path).read_text(encoding="utf-8"))
    xul = next((l for l in prof["libs"] if l["name"] == "xul.dll"), None)
    base, bid = xul["start"], xul["breakpadId"]
    out = {"profile": Path(path).name, "content_callers": Counter(), "startcmaploading": 0, "initfamily": 0, "total_ipc": 0}

    # content process with InitializeFamily markers
    for p in prof["processes"]:
        for t in p.get("threads", []):
            m = t.get("markers")
            if not isinstance(m, dict) or "data" not in m:
                continue
            sch = m["schema"]
            st = t["stringTable"]

            def nm(i):
                return st[i] if isinstance(i, int) and 0 <= i < len(st) else str(i)

            has = any(nm(r[sch.get("name", 0)]) == "PContent::Msg_InitializeFamily" for r in m["data"] if isinstance(r, list))
            if not has:
                continue
            # caller chain from samples
            ft_s, ft_d = col(t["frameTable"])
            st_s, st_d = col(t["stackTable"])
            loc_i = ft_s.get("location", 0)

            def s(i):
                return st[i] if isinstance(i, int) and 0 <= i < len(st) else i

            def frames(si, limit=40):
                o, seen = [], set()
                while isinstance(si, int) and 0 <= si < len(st_d) and si not in seen and len(o) < limit:
                    seen.add(si)
                    row = st_d[si]
                    fi = row[st_s.get("frame", 1)]
                    loc = s(ft_d[fi][loc_i]) if loc_i < len(ft_d[fi]) else None
                    if isinstance(loc, str) and loc.startswith("0x"):
                        a = int(loc, 16)
                        o.append(cache.get(f"{bid}:{a - base:#x}", loc) if base <= a < base + 0x30000000 else loc)
                    else:
                        o.append(str(loc))
                    si = row[st_s.get("prefix", 0)]
                return o

            sam = t["samples"]
            s_i, t_i = sam["schema"].get("stack", 0), sam["schema"].get("time", 1)
            for r in sam["data"]:
                if not isinstance(r, list):
                    continue
                fr = frames(r[s_i])
                text = " | ".join(fr)
                if "SendInitializeFamily" in text or "Msg_InitializeFamily" in text:
                    for k in ("AddFamilyToFontList", "SearchAllFontsForChar", "FindFontForChar", "InitScriptRun", "MakeTextRun"):
                        if k in text:
                            out["content_callers"][k] += 1
                    out["initfamily"] += 1
            # IPC markers for StartCmapLoading
            n_i, d_i = sch.get("name", 0), sch.get("data", 5)
            for r in m["data"]:
                if not isinstance(r, list):
                    continue
                if nm(r[n_i]) != "IPC":
                    continue
                data = r[d_i] if d_i < len(r) else None
                if not isinstance(data, dict):
                    continue
                mt = str(data.get("messageType"))
                if "StartCmapLoading" in mt:
                    out["startcmaploading"] += 1
                if "InitializeFamily" in mt:
                    out["total_ipc"] += 1
    return out


def main() -> None:
    cache = json.loads(CACHE.read_text(encoding="utf-8"))
    results = []
    for case in ("live", "repro"):
        for i in (1, 2, 3):
            p = GHA / f"font-cold-{case}/profile-cold_{case}_{i}.json"
            if p.exists():
                r = analyze(p, cache)
                results.append(r)
                print(f"{r['profile']:26s} initfamily_samples={r['initfamily']:4d} callers={dict(r['content_callers'])} startcmaploading_markers={r['startcmaploading']} initfamily_ipc_markers={r['total_ipc']}")
    OUT.write_text(json.dumps(results, indent=1, default=list), encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Cross-capture check v2: symbolize each profile's xul frames and count LoadCmapsRunnable/ReadCMAP."""
import json
import time
import urllib.request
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
SYMCACHE = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/cross-symbol-cache.json")
PROXY = urllib.request.ProxyHandler({"http": "http://127.0.0.1:7897", "https": "http://127.0.0.1:7897"})
OPENER = urllib.request.build_opener(PROXY)
URL = "https://symbolication.services.mozilla.com/symbolicate/v5"


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def sym(addrs, bid, base):
    out = {}
    for i in range(0, len(addrs), 150):
        ch = addrs[i:i + 150]
        body = {"jobs": [{"memoryMap": [["xul.pdb", bid]], "stacks": [[[0, a - base] for a in ch]]}]}
        req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        for attempt in range(5):
            try:
                fr = json.loads(OPENER.open(req, timeout=120).read())["results"][0]["stacks"][0]
                for a, f in zip(ch, fr):
                    nm = f.get("function", "?") if isinstance(f, dict) else "?"
                    if isinstance(f, dict) and f.get("inlines"):
                        nm += " <- " + " <- ".join(x.get("function", "?") for x in f["inlines"])
                    out[hex(a)] = nm
                break
            except Exception as e:
                if attempt == 4:
                    print("  sym fail:", e)
                else:
                    time.sleep(2)
    return out


def analyze(prof, cache):
    parent = next((t for t in prof.get("threads", []) if t.get("processType") == "default" and t.get("name") == "GeckoMain"), None)
    if not parent:
        return None
    xul = next(l for l in prof["libs"] if l["name"] == "xul.dll")
    base, bid = xul["start"], xul["breakpadId"]
    ft_s, ft_d = col(parent["frameTable"])
    st_s, st_d = col(parent["stackTable"])
    loc_i = ft_s.get("location", 0)
    strings = parent["stringTable"]

    def s(i):
        return strings[i] if isinstance(i, int) and 0 <= i < len(strings) else i

    def frames(si, limit=80):
        out, seen = [], set()
        while isinstance(si, int) and 0 <= si < len(st_d) and si not in seen and len(out) < limit:
            seen.add(si)
            row = st_d[si]
            fi = row[st_s.get("frame", 1)]
            loc = s(ft_d[fi][loc_i]) if loc_i < len(ft_d[fi]) else None
            out.append(cache.get(loc, loc) if isinstance(loc, str) else str(loc))
            si = row[st_s.get("prefix", 0)]
        return out

    sam = parent["samples"]
    s_i, t_i, cpu_i = sam["schema"].get("stack", 0), sam["schema"].get("time", 1), sam["schema"].get("threadCPUDelta")
    need = set()
    for r in sam["data"]:
        if not isinstance(r, list):
            continue
        stack = r[s_i]
        seen = set()
        while isinstance(stack, int) and stack not in seen and 0 <= stack < len(st_d):
            seen.add(stack)
            fi = st_d[stack][st_s.get("frame", 1)]
            loc = s(ft_d[fi][loc_i]) if loc_i < len(ft_d[fi]) else None
            if isinstance(loc, str) and loc.startswith("0x"):
                a = int(loc, 16)
                if base <= a < base + 0x30000000:
                    need.add(loc)
            stack = st_d[stack][st_s.get("prefix", 0)]
    todo = sorted(a for a in need if a not in cache)
    print(f"  need {len(need)} addrs, fetch {len(todo)}")
    if todo:
        cache.update(sym([int(a, 16) for a in todo], bid, base))
        # sym returns hex keys keyed by absolute; ensure keys are '0x...'
        cache_keys_fixed = {k if k.startswith("0x") else hex(int(k)): v for k, v in cache.items()}
        cache.clear()
        cache.update(cache_keys_fixed)

    cnt = {"loadcmaps": 0, "readcmap": 0, "createface": 0}
    times = []
    for r in sam["data"]:
        if not isinstance(r, list) or len(r) <= t_i:
            continue
        text = " | ".join(frames(r[s_i]))
        if "LoadCmapsRunnable::Run()" in text:
            cnt["loadcmaps"] += 1
            times.append(r[t_i])
        if "ReadCMAP" in text:
            cnt["readcmap"] += 1
        if "CreateFontFace" in text:
            cnt["createface"] += 1
    return {"samples_by_key": cnt, "loadcmaps_time_range": [min(times), max(times)] if times else None}


def main() -> None:
    cache = json.loads(SYMCACHE.read_text(encoding="utf-8")) if SYMCACHE.exists() else {}
    out = {}
    for p in PROFILES + [LOCAL / f"profile-local_live_{i}.json" for i in (1, 2, 3)]:
        if not p.exists():
            continue
        print(p.name, flush=True)
        r = analyze(json.loads(p.read_text(encoding="utf-8")), cache)
        out[p.name] = r
        print(" ", r, flush=True)
    SYMCACHE.write_text(json.dumps(cache, indent=1), encoding="utf-8")
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()

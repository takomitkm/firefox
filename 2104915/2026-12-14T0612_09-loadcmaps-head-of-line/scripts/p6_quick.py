#!/usr/bin/env python3
"""P6 independent quick check: classify all content InitializeFamily samples by caller path."""
import json
from collections import Counter
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")
CACHE = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/../../fontipc-path-b-investigation/analysis/phaseA-parent-symbols.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/p6-quick-reconcile.json")


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    cache = json.loads(CACHE.read_text(encoding="utf-8"))
    # content thread with markers
    ct = None
    for p in d["processes"]:
        for t in p.get("threads", []):
            m = t.get("markers")
            if not isinstance(m, dict) or "data" not in m:
                continue
            sch = m["schema"]
            st = t["stringTable"]

            def nm(i):
                return st[i] if isinstance(i, int) and 0 <= i < len(st) else str(i)

            if any(nm(r[sch.get("name", 0)]) == "PContent::Msg_InitializeFamily" for r in m["data"] if isinstance(r, list)):
                ct = t
                break
        if ct:
            break
    xul = next(l for l in d["libs"] if l["name"] == "xul.dll")
    base, bid = xul["start"], xul["breakpadId"]
    ft_s, ft_d = col(ct["frameTable"])
    st_s, st_d = col(ct["stackTable"])
    loc_i = ft_s.get("location", 0)
    strings = ct["stringTable"]

    def s(i):
        return strings[i] if isinstance(i, int) and 0 <= i < len(strings) else i

    def frames(si, limit=60):
        o, seen = [], set()
        while isinstance(si, int) and 0 <= si < len(st_d) and si not in seen and len(o) < limit:
            seen.add(si)
            row = st_d[si]
            fi = row[st_s.get("frame", 1)]
            loc = s(ft_d[fi][loc_i]) if loc_i < len(ft_d[fi]) else None
            if isinstance(loc, str) and loc.startswith("0x"):
                a = int(loc, 16)
                o.append(cache.get(loc, loc) if base <= a < base + 0x30000000 else loc)
            else:
                o.append(str(loc))
            si = row[st_s.get("prefix", 0)]
        return o

    sam = ct["samples"]
    s_i, t_i = sam["schema"].get("stack", 0), sam["schema"].get("time", 1)
    # six intervals
    ivs = [(154.8063, 161.5139), (429.9028, 430.2758), (470.0783, 667.4346), (718.4784, 782.6493), (782.6621, 782.8723), (782.8742, 808.1012)]
    counts = Counter()
    per_tx = {}
    for idx, (a, b) in enumerate(ivs, 1):
        c = Counter()
        rows = [r for r in sam["data"] if isinstance(r, list) and len(r) > t_i and isinstance(r[t_i], (int, float)) and a <= r[t_i] <= b]
        for r in rows:
            fr = frames(r[s_i])
            text = " | ".join(fr)
            if "Msg_InitializeFamily" not in text:
                continue
            if "SearchAllFontsForChar" in text:
                k = "SearchAllFontsForChar"
            elif "FindFontForChar" in text:
                k = "FindFontForChar"
            elif "AddFamilyToFontList" in text:
                k = "AddFamilyToFontList"
            else:
                k = "unknown"
            c[k] += 1
            counts[k] += 1
        per_tx[f"tx{idx}"] = {"samples": len(rows), "callers": dict(c)}
    print("all content InitializeFamily samples by caller:", dict(counts))
    for k, v in per_tx.items():
        print(k, v)
    OUT.write_text(json.dumps({"total": dict(counts), "per_tx": per_tx}, indent=1), encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()

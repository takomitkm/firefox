#!/usr/bin/env python3
"""Phase A map every parent font-related sample in cold_live_1 to nearest IPC transaction."""
import json
from pathlib import Path

BASE = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live")
SYMS = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-parent-symbols.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-font-sample-map.json")


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def frames(t, si, syms, limit=300):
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
    def ivals(t):
        m = t["markers"]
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
        return [(ss[i], es[i]) for i in range(min(len(ss), len(es)))]
    ct = next(t for p in prof["processes"] for t in p["threads"] if ivals(t))
    intervals = ivals(ct)
    print("intervals:", [(round(s, 2), round(e, 2)) for s, e in intervals])
    terms = ("InitializeFamily", "ReadCMAP", "gfxPlatformFontList", "gfxDWriteFontList", "gfxWindowsPlatform",
             "DWrite", "DirectWrite", "FontList", "AddFaces", "CreateFontFace", "CreateFontInstance",
             "HasVariationsInternal", "SharedFontList", "BundledFontLoader")
    hits = []
    for ti, t in enumerate(prof["threads"]):
        sam = t.get("samples")
        if not isinstance(sam, dict) or "data" not in sam:
            continue
        t_i = sam["schema"].get("time", 1)
        s_i = sam["schema"].get("stack", 0)
        cpu_i = sam["schema"].get("threadCPUDelta")
        for row in sam["data"]:
            if not isinstance(row, list) or len(row) <= t_i:
                continue
            tm = row[t_i]
            if not isinstance(tm, (int, float)):
                continue
            names = frames(t, row[s_i], syms)
            matched = [n for n in names if any(k in n for k in terms)]
            if not matched:
                continue
            inside = [i + 1 for i, (s, e) in enumerate(intervals) if s <= tm <= e]
            nearest = min(intervals, key=lambda se: min(abs(tm - se[0]), abs(tm - se[1])))
            nid = intervals.index(nearest) + 1
            hits.append({"thread": t["name"], "time": tm, "cpu_ns": row[cpu_i] if cpu_i is not None and cpu_i < len(row) else None,
                         "inside_tx": inside, "nearest_tx": nid, "delta_to_nearest": round(min(tm - nearest[0], nearest[1] - tm), 3),
                         "matched": matched[:6], "stack": names[:12]})
    OUT.write_text(json.dumps({"intervals": intervals, "hits": hits}, indent=1), encoding="utf-8")
    print(f"total font-related parent samples: {len(hits)}")
    for h in hits:
        print(f"  t={h['time']:.3f} {h['thread']} inside={h['inside_tx']} nearest=tx{h['nearest_tx']} delta={h['delta_to_nearest']:.3f} :: {h['matched'][0][:90]}")
    print("wrote", OUT)


if __name__ == "__main__":
    main()

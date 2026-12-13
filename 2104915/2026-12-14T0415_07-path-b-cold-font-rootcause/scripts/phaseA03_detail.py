#!/usr/bin/env python3
"""Phase A detailed classification of parent GeckoMain samples inside exact IPC windows."""
import json
from collections import Counter
from pathlib import Path

BASE = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live")
SYMS = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-parent-symbols.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-detailed-classification.json")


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
        name = syms.get(raw, raw) if isinstance(raw, str) else raw
        out.append(name)
        si = row[st_s.get("prefix", 0)]
    return out


def category(names):
    text = " | ".join(names)
    if any(k in text for k in ("InitializeFamily", "ReadCMAP", "gfxPlatformFontList", "gfxDWriteFontList", "gfxWindowsPlatform", "DWrite", "DirectWrite", "FontList", "AddFaces", "CreateFontFace", "CreateFontInstance")):
        return "font"
    if "js::frontend::" in text or "js::Interpret" in text or "js::jit::" in text or "BytecodeEmitter" in text:
        return "js_parse_or_jit"
    if "nsZip" in text or "_shexp_match" in text or "_valid_subexp" in text:
        return "zip_or_glob"
    if "gfxFontCache" in text or "nsBlockFrame::Reflow" in text:
        return "reflow_or_fontcache"
    if "ntdll" in text.lower() or "0x7ff898045ea4" in text or "<unknown" in text:
        return "unknown_or_wait"
    if "Profiling" in text or "nsTArray" in text or "HashTable" in text:
        return "browser_startup_other"
    return "other"


def main():
    syms = json.loads(SYMS.read_text(encoding="utf-8"))
    prof = json.loads((BASE / "profile-cold_live_1.json").read_text(encoding="utf-8"))
    # find content intervals
    def ivals(t):
        strings = t["stringTable"]
        m = t["markers"]
        s_i, e_i, n_i, ph_i = m["schema"]["startTime"], m["schema"]["endTime"], m["schema"]["name"], m["schema"]["phase"]
        ss, es = [], []
        for r in m["data"]:
            if not isinstance(r, list) or len(r) <= ph_i:
                continue
            nm = strings[r[n_i]] if isinstance(r[n_i], int) else str(r[n_i])
            if nm != "PContent::Msg_InitializeFamily":
                continue
            ts = r[s_i] if r[ph_i] == 2 else r[e_i] if r[ph_i] == 3 else None
            (ss if r[ph_i] == 2 else es).append(ts)
        return [(ss[i], es[i], es[i] - ss[i]) for i in range(min(len(ss), len(es)))]
    ct = next(t for p in prof["processes"] for t in p["threads"] if ivals(t))
    intervals = ivals(ct)
    gmt = next(t for t in prof["threads"] if t.get("processType") == "default" and t.get("name") == "GeckoMain")
    sam = gmt["samples"]
    si_t = sam["schema"].get("time", 1)
    si_s = sam["schema"].get("stack", 0)
    si_cpu = sam["schema"].get("threadCPUDelta")
    out = {}
    for idx, (s, e, dur) in enumerate(intervals, 1):
        rec = {"start": s, "end": e, "duration": dur, "categories": {}, "font_samples": [], "sample_times": []}
        cats = Counter()
        for row in sam["data"]:
            if not isinstance(row, list) or len(row) <= si_t:
                continue
            tm = row[si_t]
            if not isinstance(tm, (int, float)) or not (s <= tm <= e):
                continue
            names = frames(gmt, row[si_s], syms)
            cat = category(names)
            cats[cat] += 1
            cpu = row[si_cpu] if si_cpu is not None and si_cpu < len(row) else None
            rec["sample_times"].append({"time": tm, "cpu_ns": cpu, "cat": cat, "leaf": names[0] if names else "?"})
            if cat == "font":
                rec["font_samples"].append({"time": tm, "stack": names[:20]})
        rec["categories"] = dict(cats)
        out[f"tx{idx}"] = rec
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    for k, v in out.items():
        if v["duration"] < 1:
            continue
        print(f"==== {k} {v['start']:.3f}-{v['end']:.3f} dur={v['duration']:.3f} categories={v['categories']} font_samples={len(v['font_samples'])}")
        for t in v["sample_times"][:12]:
            print(f"  {t['time']:.3f} cpu={t['cpu_ns']} cat={t['cat']} leaf={t['leaf'][:70]}")
    print("wrote", OUT)


if __name__ == "__main__":
    main()

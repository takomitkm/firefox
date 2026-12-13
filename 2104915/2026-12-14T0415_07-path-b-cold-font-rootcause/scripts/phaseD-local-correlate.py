#!/usr/bin/env python3
"""Phase D: correlate parent samples inside local warm capture IPC windows."""
import json
from pathlib import Path

BASE = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/captures/warm")
OUT = BASE / "local-warm-parent-correlation.json"


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def frame_names(t, si, limit=200):
    fs, fd = col(t["frameTable"])
    ss, sd = col(t["stackTable"])
    st = t["stringTable"]
    out = []
    seen = set()
    while isinstance(si, int) and 0 <= si < len(sd) and si not in seen and len(out) < limit:
        seen.add(si)
        row = sd[si]
        fi = row[ss.get("frame", 1)]
        loc = fd[fi][fs.get("location", 0)]
        out.append(st[loc] if isinstance(loc, int) else str(loc))
        si = row[ss.get("prefix", 0)]
    return out


def intervals(prof):
    for p in prof["processes"]:
        for t in p.get("threads", []):
            m = t.get("markers")
            if not isinstance(m, dict) or "data" not in m:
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
            if ss and es:
                ss.sort(); es.sort()
                return [(ss[i], es[i]) for i in range(min(len(ss), len(es)))]
    return []


def main():
    out = {}
    terms = ("InitializeFamily", "ReadCMAP", "gfxPlatformFontList", "gfxDWriteFontList", "DWrite", "DirectWrite", "CreateFontFace")
    for i in (1, 2, 3):
        name = f"local_live_{i}"
        prof = json.loads((BASE / f"profile-{name}.json").read_text(encoding="utf-8"))
        iv = intervals(prof)
        gms = [t for t in prof.get("threads", []) if t.get("processType") == "default" and t.get("name") == "GeckoMain"]
        rec = {"intervals": iv, "gecko": []}
        for gm in gms:
            sam = gm.get("samples")
            if not isinstance(sam, dict) or "data" not in sam:
                continue
            t_i = sam["schema"].get("time", 1)
            s_i = sam["schema"].get("stack", 0)
            cpu_i = sam["schema"].get("threadCPUDelta")
            for j, (s, e) in enumerate(iv, 1):
                samples = [r for r in sam["data"] if isinstance(r, list) and len(r) > t_i and isinstance(r[t_i], (int, float)) and s <= r[t_i] <= e]
                font = 0
                cats = {}
                cpu = 0
                for r in samples:
                    names = frame_names(gm, r[s_i])
                    text = " | ".join(names)
                    if any(k in text for k in terms):
                        font += 1
                    if any(k in text for k in ("js::frontend::", "js::Interpret", "BytecodeEmitter")):
                        cats["js"] = cats.get("js", 0) + 1
                    if isinstance(r[cpu_i], (int, float)) and r[cpu_i] > 0:
                        cpu += r[cpu_i]
                rec["gecko"].append({"tx": j, "duration": e - s, "samples": len(samples), "cpu_ms": cpu / 1e6,
                                     "font_samples": font, "js_samples": cats.get("js", 0)})
        out[name] = rec
        print(f"{name}: " + ", ".join(f"tx{g['tx']}={g['duration']:.1f}ms/samples={g['samples']}/cpu={g['cpu_ms']:.1f}/font={g['font_samples']}/js={g['js_samples']}" for g in rec["gecko"]))
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()

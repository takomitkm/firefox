#!/usr/bin/env python3
"""Cross-capture blocking analysis: per profile, IPC T2/T4/T8 and whether LoadCmaps occupies T2->T4."""
import json
import time
import urllib.request
from pathlib import Path

OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/cross-capture-blocking.json")
CACHE = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/cross-offset-symbol-cache.json")  # keyed by bid:offset
PROXY = urllib.request.ProxyHandler({"http": "http://127.0.0.1:7897", "https": "http://127.0.0.1:7897"})
OPENER = urllib.request.build_opener(PROXY)
URL = "https://symbolication.services.mozilla.com/symbolicate/v5"

GHA = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223")
PROFILES = [
    GHA / "font-cold-live/profile-cold_live_1.json",
    GHA / "font-cold-live/profile-cold_live_2.json",
    GHA / "font-cold-live/profile-cold_live_3.json",
    GHA / "font-cold-repro/profile-cold_repro_1.json",
    GHA / "font-cold-repro/profile-cold_repro_2.json",
    GHA / "font-cold-repro/profile-cold_repro_3.json",
    Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/captures/warm/profile-local_live_1.json"),
    Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/captures/warm/profile-local_live_2.json"),
    Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/captures/warm/profile-local_live_3.json"),
]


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
                    out[f"{bid}:{a - base:#x}"] = nm
                break
            except Exception as e:
                if attempt == 4:
                    print("  sym fail:", e)
                else:
                    time.sleep(2)
    return out


def main() -> None:
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    result = {}
    for p in PROFILES:
        if not p.exists():
            continue
        prof = json.loads(p.read_text(encoding="utf-8"))
        xul = next((l for l in prof.get("libs", []) if l["name"] == "xul.dll"), None)
        if not xul:
            print(p.name, "no xul")
            continue
        base, bid = xul["start"], xul["breakpadId"]

        parent = next((t for t in prof.get("threads", []) if t.get("processType") == "default" and t.get("name") == "GeckoMain"), None)
        if not parent:
            continue
        ft_s, ft_d = col(parent["frameTable"])
        st_s, st_d = col(parent["stackTable"])
        loc_i = ft_s.get("location", 0)
        strings = parent["stringTable"]

        def s(i):
            return strings[i] if isinstance(i, int) and 0 <= i < len(strings) else i

        def frames(si, limit=70):
            out, seen = [], set()
            while isinstance(si, int) and 0 <= si < len(st_d) and si not in seen and len(out) < limit:
                seen.add(si)
                row = st_d[si]
                fi = row[st_s.get("frame", 1)]
                loc = s(ft_d[fi][loc_i]) if loc_i < len(ft_d[fi]) else None
                if isinstance(loc, str) and loc.startswith("0x"):
                    a = int(loc, 16)
                    if base <= a < base + 0x30000000:
                        out.append(cache.get(f"{bid}:{a - base:#x}", loc))
                    else:
                        out.append(loc)
                else:
                    out.append(str(loc))
                si = row[st_s.get("prefix", 0)]
            return out

        sam = parent["samples"]
        s_i, t_i = sam["schema"].get("stack", 0), sam["schema"].get("time", 1)

        # fetch needed
        need = set()
        for r in sam["data"]:
            if not isinstance(r, list):
                continue
            for x in frames(r[s_i]):
                if isinstance(x, str) and x.startswith("0x"):
                    a = int(x, 16)
                    if base <= a < base + 0x30000000:
                        need.add(f"{bid}:{a - base:#x}")
        todo = sorted(k for k in need if k not in cache)
        if todo:
            print(f"{p.name}: fetch {len(todo)}", flush=True)
            # pass ABSOLUTE addresses to sym(), which subtracts base internally
            addrs = [base + int(k.split(":", 1)[1], 16) for k in todo]
            cache.update(sym(addrs, bid, base))
            CACHE.write_text(json.dumps(cache, indent=1), encoding="utf-8")

        # parent IPC markers for InitializeFamily
        m = parent.get("markers")
        sch = m["schema"] if isinstance(m, dict) else {}
        n_i, d_i = sch.get("name", 0), sch.get("data", 5)
        by_seq = {}
        if isinstance(m, dict) and "data" in m:
            for r in m["data"]:
                if not isinstance(r, list) or s(r[n_i]) != "IPC":
                    continue
                data = r[d_i] if d_i < len(r) else None
                if not isinstance(data, dict) or "InitializeFamily" not in str(data.get("messageType")):
                    continue
                seq = data.get("messageSeqno")
                by_seq.setdefault(seq, []).append(data)
        txs = []
        for seq, rows in by_seq.items():
            recv = [x for x in rows if x.get("direction") == "receiving"]
            rep = [x for x in rows if x.get("direction") == "sending"]
            t2 = min([x["startTime"] for x in recv if x.get("phase") == "transferEnd"], default=None)
            t4 = min([x["startTime"] for x in recv if x.get("phase") == "endpoint"], default=None)
            t8 = min([x["startTime"] for x in rep if x.get("phase") == "endpoint"], default=None)
            if t2 is None or t4 is None:
                continue
            # samples in dispatch window
            rows2 = [r for r in sam["data"] if isinstance(r, list) and len(r) > t_i and isinstance(r[t_i], (int, float)) and t2 <= r[t_i] <= t4]
            load = 0
            font = 0
            for r in rows2:
                text = " | ".join(frames(r[s_i]))
                if "LoadCmapsRunnable::Run()" in text:
                    load += 1
                if any(k in text for k in ("ReadCMAP", "CreateFontFace", "CopyFontTable", "gfxPlatformFontList::InitializeFamily")):
                    font += 1
            txs.append({"seq": seq, "T2": t2, "T4": t4, "T8": t8,
                        "dispatch_delay": t4 - t2, "handler": (t8 - t4) if t8 is not None else None,
                        "samples_in_delay": len(rows2), "loadcmaps_samples": load, "font_samples": font})
        txs.sort(key=lambda x: x["T2"])
        result[p.name] = {"transactions": txs}
        print(f"\n=== {p.name} ===")
        for x in txs:
            print(f" seq={x['seq']} T2={x['T2']:.3f} T4={x['T4']:.3f} delay={x['dispatch_delay']:.3f} handler={(x['handler'] if x['handler'] is not None else 0):.3f} "
                  f"delay_samples={x['samples_in_delay']} loadcmaps={x['loadcmaps_samples']} font={x['font_samples']}")
    OUT.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()

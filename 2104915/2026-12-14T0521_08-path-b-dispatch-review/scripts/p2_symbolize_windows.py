#!/usr/bin/env python3
"""P2: symbolize all parent addresses in aligned dispatch/handler windows and dump full stacks."""
import json
import time
import urllib.request
from collections import Counter
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")
SYMS = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-parent-symbols.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation/analysis/p2-window-stacks.json")
TIMELINE = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation/analysis/p2-dispatch-timeline.json")
PROXY = urllib.request.ProxyHandler({"http": "http://127.0.0.1:7897", "https": "http://127.0.0.1:7897"})
OPENER = urllib.request.build_opener(PROXY)
URL = "https://symbolication.services.mozilla.com/symbolicate/v5"


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def symbolize(addrs, bid, base):
    out = {}
    for i in range(0, len(addrs), 150):
        chunk = addrs[i:i + 150]
        body = {"jobs": [{"memoryMap": [["xul.pdb", bid]], "stacks": [[[0, a - base] for a in chunk]]}]}
        req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        for attempt in range(5):
            try:
                frames = json.loads(OPENER.open(req, timeout=120).read())["results"][0]["stacks"][0]
                for a, f in zip(chunk, frames):
                    if isinstance(f, dict):
                        name = f.get("function", "?")
                        if f.get("inlines"):
                            name += " <- " + " <- ".join(x.get("function", "?") for x in f["inlines"])
                        out[hex(a)] = name
                    else:
                        out[hex(a)] = str(f)
                break
            except Exception as e:
                if attempt == 4:
                    print("  symbolication failed:", e)
                else:
                    time.sleep(2)
    return out


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    syms = json.loads(SYMS.read_text(encoding="utf-8"))
    timeline = json.loads(TIMELINE.read_text(encoding="utf-8"))
    xul = next(l for l in d["libs"] if l["name"] == "xul.dll")
    base, bid = xul["start"], xul["breakpadId"]

    parent = next(t for t in d["threads"] if t.get("name") == "GeckoMain" and t.get("processType") == "default")
    ft_s, ft_d = col(parent["frameTable"])
    st_s, st_d = col(parent["stackTable"])
    loc_i = ft_s.get("location", 0)
    impl_i = ft_s.get("implementation", 3)

    def s(i):
        return parent["stringTable"][i] if isinstance(i, int) and 0 <= i < len(parent["stringTable"]) else i

    def stack_frames(si, limit=120):
        out, seen = [], set()
        while isinstance(si, int) and 0 <= si < len(st_d) and si not in seen and len(out) < limit:
            seen.add(si)
            row = st_d[si]
            fi = row[st_s.get("frame", 1)]
            frow = ft_d[fi]
            impl = frow[impl_i] if impl_i < len(frow) else None
            loc = s(frow[loc_i]) if loc_i < len(frow) else None
            out.append({"js": impl is not None, "loc": loc, "impl": s(impl) if impl is not None else None,
                        "win": frow[2] if len(frow) > 2 else 0})
            si = row[st_s.get("prefix", 0)]
        return out

    sam_s, sam_d = col(parent["samples"])
    time_i, stack_i, cpu_i = sam_s.get("time", 1), sam_s.get("stack", 0), sam_s.get("threadCPUDelta")

    windows = []
    for rec in timeline["transactions"]:
        if rec.get("parent_transferEnd_T2") is not None and rec.get("parent_dispatch_T4") is not None:
            windows.append((f"tx{rec['tx']}_dispatch", rec["parent_transferEnd_T2"], rec["parent_dispatch_T4"]))
        if rec.get("parent_dispatch_T4") is not None and rec.get("parent_reply_T8") is not None:
            windows.append((f"tx{rec['tx']}_handler", rec["parent_dispatch_T4"], rec["parent_reply_T8"]))

    need = set()
    window_rows = {}
    for label, a, b in windows:
        rows = [r for r in sam_d if isinstance(r, list) and len(r) > time_i and isinstance(r[time_i], (int, float)) and a <= r[time_i] <= b]
        window_rows[label] = rows
        for r in rows:
            for f in stack_frames(r[stack_i]):
                loc = f["loc"]
                if not f["js"] and isinstance(loc, str) and loc.startswith("0x"):
                    addr = int(loc, 16)
                    if base <= addr < base + 0x30000000:
                        need.add(addr)
    todo = sorted(a for a in need if hex(a) not in syms)
    print(f"need {len(need)} addresses, fetching {len(todo)}")
    if todo:
        syms.update(symbolize(todo, bid, base))
        SYMS.write_text(json.dumps(syms, indent=1), encoding="utf-8")

    def name_of(f):
        if f["js"]:
            return "JS:" + str(f["loc"])
        loc = f["loc"]
        if isinstance(loc, str) and loc.startswith("0x"):
            return syms.get(loc, loc)
        return str(loc)

    out = {}
    for label, a, b in windows:
        rows = window_rows[label]
        if not rows:
            continue
        leaf = Counter()
        stacks = Counter()
        cpu = 0.0
        font_leaf = Counter()
        for r in rows:
            fr = [name_of(f) for f in stack_frames(r[stack_i])]
            if not fr:
                continue
            leaf[fr[0][:110]] += 1
            # find first font-ish frame and context
            stacks[" <- ".join(fr[:6])[:400]] += 1
            if any(k in " | ".join(fr) for k in ("ReadCMAP", "CreateFontFace", "CreateFontInstance", "gfxPlatformFontList", "gfxDWriteFont")):
                font_leaf[fr[0][:110]] += 1
            if isinstance(r[cpu_i], (int, float)) and r[cpu_i] > 0:
                cpu += r[cpu_i] / 1e6
        out[label] = {"start": a, "end": b, "samples": len(rows), "cpu_ms": cpu,
                      "leaf": leaf.most_common(15), "font_leaf": font_leaf.most_common(15),
                      "top_stacks": stacks.most_common(8)}
        print(f"\n===== {label} [{a:.3f},{b:.3f}] dur={b-a:.3f} samples={len(rows)} cpu={cpu:.3f}ms")
        print("  leaves:")
        for k, v in leaf.most_common(8):
            print(f"    {v:4d} {k}")
        print("  font leaves:")
        for k, v in font_leaf.most_common(8):
            print(f"    {v:4d} {k}")
        print("  top stacks:")
        for k, v in stacks.most_common(4):
            print(f"    {v:4d} {k}")

    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()

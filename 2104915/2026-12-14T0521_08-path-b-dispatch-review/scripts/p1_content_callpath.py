#!/usr/bin/env python3
"""P1: per-transaction content-side call path, fully symbolized, to distinguish BuildFontList vs FindFontForChar."""
import json
import time
import urllib.request
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")
SYMS = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-parent-symbols.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation/analysis/p1-content-callpath.json")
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
                        nm = f.get("function", "?")
                        if f.get("inlines"):
                            nm += " <- " + " <- ".join(x.get("function", "?") for x in f["inlines"])
                        out[hex(a)] = nm
                    else:
                        out[hex(a)] = str(f)
                break
            except Exception as e:
                if attempt == 4:
                    print("  sym fail:", e)
                else:
                    time.sleep(2)
    return out


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    syms = json.loads(SYMS.read_text(encoding="utf-8"))
    libs = sorted(((l["start"], l["end"], l["name"], l.get("breakpadId")) for l in d["libs"]), key=lambda x: x[0])

    def lib_of(addr):
        for st, en, name, bid in libs:
            if st <= addr < en:
                return name, addr - st, bid
        return None, 0, None

    # content thread with markers
    ct = None
    ivs = []
    for p in d["processes"]:
        for t in p.get("threads", []):
            m = t.get("markers")
            if not isinstance(m, dict) or "data" not in m:
                continue
            schm = m["schema"]
            st = t["stringTable"]

            def nm(i):
                return st[i] if isinstance(i, int) and 0 <= i < len(st) else str(i)

            ss, es = [], []
            for r in m["data"]:
                if not isinstance(r, list):
                    continue
                if nm(r[schm.get("name", 0)]) != "PContent::Msg_InitializeFamily":
                    continue
                ph = r[schm.get("phase", 3)]
                ts = r[schm.get("startTime", 1)] if ph == 2 else r[schm.get("endTime", 2)] if ph == 3 else None
                if isinstance(ts, (int, float)) and ts > 0:
                    (ss if ph == 2 else es).append(ts)
            if ss and es:
                ss.sort(); es.sort()
                ivs = [(ss[i], es[i]) for i in range(min(len(ss), len(es)))]
                ct = t
                break
        if ivs:
            break

    ft_s, ft_d = col(ct["frameTable"])
    st_s, st_d = col(ct["stackTable"])
    loc_i, impl_i = ft_s.get("location", 0), ft_s.get("implementation", 3)
    strings = ct["stringTable"]

    def s(i):
        return strings[i] if isinstance(i, int) and 0 <= i < len(strings) else i

    sam_s, sam_d = col(ct["samples"])
    time_i, stack_i = sam_s.get("time", 1), sam_s.get("stack", 0)

    def raw_frames(si, limit=120):
        out, seen = [], set()
        while isinstance(si, int) and 0 <= si < len(st_d) and si not in seen and len(out) < limit:
            seen.add(si)
            row = st_d[si]
            fi = row[st_s.get("frame", 1)]
            frow = ft_d[fi]
            impl = frow[impl_i] if impl_i < len(frow) else None
            out.append({"js": impl is not None, "loc": s(frow[loc_i]) if loc_i < len(frow) else None})
            si = row[st_s.get("prefix", 0)]
        return out

    # collect windows and xul addresses
    need = set()
    rows_by_tx = {}
    for idx, (a, b) in enumerate(ivs, 1):
        rows = [r for r in sam_d if isinstance(r, list) and len(r) > time_i and isinstance(r[time_i], (int, float)) and a <= r[time_i] <= b]
        rows_by_tx[idx] = rows
        for r in rows:
            for f in raw_frames(r[stack_i]):
                if not f["js"] and isinstance(f["loc"], str) and f["loc"].startswith("0x"):
                    addr = int(f["loc"], 16)
                    lib, off, _ = lib_of(addr)
                    if lib == "xul.dll" and hex(addr) not in syms:
                        need.add(addr)
    todo = sorted(need)
    print("xul addrs needing symbols:", len(todo))
    if todo:
        xul = next(l for l in d["libs"] if l["name"] == "xul.dll")
        syms.update(symbolize(todo, xul["breakpadId"], xul["start"]))
        SYMS.write_text(json.dumps(syms, indent=1), encoding="utf-8")

    def name_of(f):
        if f["js"]:
            return "JS:" + str(f["loc"])
        loc = f["loc"]
        if isinstance(loc, str) and loc.startswith("0x"):
            addr = int(loc, 16)
            lib, off, _ = lib_of(addr)
            if lib == "xul.dll":
                return syms.get(loc, f"xul.dll+{off:#x}")
            if lib:
                return f"{lib}+{off:#x}"
            return f"??+{loc}"
        return str(loc)

    out = {}
    for idx in sorted(rows_by_tx):
        rows = rows_by_tx[idx]
        # pick a sample whose stack contains InitializeFamily
        chosen = None
        for r in rows:
            fr = raw_frames(r[stack_i])
            names = [name_of(x) for x in fr]
            if any("InitializeFamily" in n for n in names):
                chosen = (r[time_i], names)
                break
        if not chosen:
            continue
        tm, names = chosen
        # find marker and its caller frames
        pos = next((i for i, n in enumerate(names) if "Msg_InitializeFamily" in n), None)
        callers = names[pos + 1:pos + 14] if pos is not None else names[:14]
        out[f"tx{idx}"] = {"time": tm, "callers": callers, "stack_head": names[:pos + 14] if pos else names[:20]}
        print(f"\n===== tx{idx} sample t={tm:.3f}")
        for i, n in enumerate(names[:26]):
            tag = " <-- marker" if "Msg_InitializeFamily" in n else ""
            print(f"  {i:2d} {n[:150]}{tag}")
        # path classification
        text = " | ".join(callers)
        if "AddFamilyToFontList" in text and "FindFontForChar" not in text:
            path = "BuildFontList->AddFamilyToFontList"
        elif "FindFontForChar" in text:
            path = "FindFontForChar->(fallback)->InitializeFamily"
        else:
            path = "other"
        print("  classified path:", path)

    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()

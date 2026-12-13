#!/usr/bin/env python3
"""P0 step 4: decode module marker names and JS-frame identity with correct field semantics."""
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")
SYMS = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-parent-symbols.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation/analysis/p0-parent-js-identity.json")


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


LOC_RE = re.compile(r"^(?:(.*?) \()?([a-z][a-z0-9+.-]*://[^():]+|self-hosted)(?::(\d+):(\d+))?\)?$")


def parse_loc(loc):
    """Parse 'name (url:line:col)' or 'url:line:col' or 'self-hosted:...'."""
    if not isinstance(loc, str):
        return None
    m = LOC_RE.match(loc)
    if not m:
        return {"raw": loc, "func": None, "url": None, "line": None, "col": None}
    func, url, line, colu = m.groups()
    return {"raw": loc, "func": func, "url": url, "line": int(line) if line else None, "col": int(colu) if colu else None}


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    syms = json.loads(SYMS.read_text(encoding="utf-8"))
    page_map = {pg["innerWindowID"]: pg["url"] for pg in d.get("pages", [])}
    parent = next(t for t in d["threads"] if t.get("name") == "GeckoMain" and t.get("processType") == "default")
    strings = parent["stringTable"]

    def s(i):
        return strings[i] if isinstance(i, int) and 0 <= i < len(strings) else (i if isinstance(i, str) else None)

    ft_s, ft_d = col(parent["frameTable"])
    st_s, st_d = col(parent["stackTable"])
    loc_i, impl_i, rel_i, win_i, line_i, col_i = (ft_s.get(k, dflt) for k, dflt in
                                                  (("location", 0), ("implementation", 3), ("relevantForJS", 1), ("innerWindowID", 2), ("line", 4), ("column", 5)))

    rows_dump = []
    for row in ft_d:
        impl = row[impl_i] if impl_i < len(row) else None
        if impl is None:
            continue
        rows_dump.append(row)
        if len(rows_dump) >= 8:
            break
    print("raw JS frame rows (first 8):")
    for r in rows_dump:
        print("  ", r, "-> location:", s(r[loc_i]), "| impl:", s(r[impl_i]) if impl_i < len(r) else None)

    def frame(fi):
        row = ft_d[fi]
        loc_raw = row[loc_i] if loc_i < len(row) else None
        impl = row[impl_i] if impl_i < len(row) else None
        is_js = impl is not None
        if is_js:
            parsed = parse_loc(s(loc_raw))
            return {"is_js": True, "implementation": s(impl), "location": s(loc_raw), "parsed": parsed,
                    "frame_line": row[line_i] if line_i < len(row) else None,
                    "frame_col": row[col_i] if col_i < len(row) else None,
                    "relevantForJS": bool(row[rel_i]) if rel_i < len(row) else False,
                    "innerWindowID": row[win_i] if win_i < len(row) else 0}
        name = s(loc_raw)
        if isinstance(name, str) and name.startswith("0x"):
            name = syms.get(name, name)
        return {"is_js": False, "name": name, "innerWindowID": row[win_i] if win_i < len(row) else 0,
                "relevantForJS": bool(row[rel_i]) if rel_i < len(row) else False}

    def stack(si, limit=200):
        out, seen = [], set()
        while isinstance(si, int) and 0 <= si < len(st_d) and si not in seen and len(out) < limit:
            seen.add(si)
            row = st_d[si]
            out.append(frame(row[st_s.get("frame", 1)]))
            si = row[st_s.get("prefix", 0)]
        return out

    # intervals
    def s_local(t, i):
        st = t["stringTable"]
        return st[i] if isinstance(i, int) and 0 <= i < len(st) else str(i)

    ivs = None
    for p in d["processes"]:
        for t in p.get("threads", []):
            m = t.get("markers")
            if not isinstance(m, dict) or "data" not in m:
                continue
            sch = m["schema"]
            ss, es = [], []
            for r in m["data"]:
                if not isinstance(r, list):
                    continue
                if s_local(t, r[sch.get("name", 0)]) != "PContent::Msg_InitializeFamily":
                    continue
                ph = r[sch.get("phase", 3)]
                ts = r[sch.get("startTime", 1)] if ph == 2 else r[sch.get("endTime", 2)] if ph == 3 else None
                (ss if ph == 2 else es).append(ts)
            if ss and es:
                ss.sort(); es.sort()
                ivs = [(ss[i], es[i]) for i in range(min(len(ss), len(es)))]
                break
        if ivs:
            break

    sam_s, sam_d = col(parent["samples"])
    time_i, stack_i, cpu_i = sam_s.get("time", 1), sam_s.get("stack", 0), sam_s.get("threadCPUDelta")

    result = {}
    for idx in (1, 3, 4, 6):
        s0, s1 = ivs[idx - 1]
        samples = [r for r in sam_d if isinstance(r, list) and len(r) > time_i and isinstance(r[time_i], (int, float)) and s0 <= r[time_i] <= s1]
        js_by_url = Counter()
        js_by_func = Counter()
        impl = Counter()
        windows = Counter()
        samples_with_js = 0
        examples = []
        for r in samples:
            stk = stack(r[stack_i])
            js = [f for f in stk if f["is_js"]]
            if js:
                samples_with_js += 1
                for f in js:
                    p = f["parsed"] or {}
                    url = p.get("url") or "UNPARSED"
                    js_by_url[url] += 1
                    js_by_func[(p.get("func") or "anonymous", url, p.get("line"))] += 1
                    impl[f["implementation"]] += 1
                    windows[f["innerWindowID"]] += 1
            if js and len(examples) < 4:
                examples.append({"time": r[time_i], "cpu_ns": r[cpu_i] if cpu_i is not None and cpu_i < len(r) else None,
                                 "js": [{"impl": f["implementation"], "loc": f["location"], "line": f["frame_line"],
                                         "col": f["frame_col"], "win": f["innerWindowID"]} for f in js[:6]]})
        result[f"tx{idx}"] = {
            "start": s0, "end": s1, "samples": len(samples), "samples_with_js": samples_with_js,
            "implementations": dict(impl),
            "innerWindowID_counts": {str(k): v for k, v in windows.items()},
            "innerWindowID_pages": {str(k): page_map.get(k, "chrome-module/no-window") for k in windows},
            "js_by_url": js_by_url.most_common(30),
            "js_by_func": [{"func": k[0], "url": k[1], "line": k[2], "count": v} for k, v in js_by_func.most_common(40)],
            "examples": examples,
        }
        print(f"\n===== tx{idx} {s0:.3f}-{s1:.3f} samples={len(samples)} with_js={samples_with_js}")
        print("  impls:", dict(impl))
        print("  windows:", {str(k): page_map.get(k, "chrome/no-window") for k in windows})
        print("  top source URLs:")
        for u, c in js_by_url.most_common(12):
            print(f"    {c:4d} {u}")
        print("  top funcs:")
        for k, v in js_by_func.most_common(12):
            print(f"    {v:4d} {k[0]} @ {k[1]}:{k[2]}")

    # module markers with names
    print("\n=== module marker names (parent GeckoMain, all time) ===")
    m = parent.get("markers")
    marker_names = Counter()
    marker_windows = defaultdict(Counter)
    if isinstance(m, dict) and "data" in m:
        sch = m["schema"]
        n_i, s_i, e_i, ph_i, d_i = sch.get("name", 0), sch.get("startTime", 1), sch.get("endTime", 2), sch.get("phase", 3), sch.get("data", 5)
        wanted = {"ChromeUtils.importESModule", "ModuleEvaluation", "ScriptLoadRequestList::AppendElement"}
        for r in m["data"]:
            if not isinstance(r, list):
                continue
            nm = s(r[n_i]) if isinstance(r[n_i], int) else str(r[n_i])
            if nm not in wanted:
                continue
            data = r[d_i] if d_i < len(r) else None
            detail = None
            if isinstance(data, dict):
                if "name" in data and isinstance(data["name"], int):
                    detail = s(data["name"])
                elif isinstance(data.get("stack"), dict):
                    detail = None
            tm = r[s_i] if r[ph_i] in (0, 2) else r[e_i]
            if not isinstance(tm, (int, float)):
                continue
            key = (nm, detail)
            marker_names[key] += 1
            for j, (a, b) in enumerate(ivs, 1):
                if a <= tm <= b:
                    marker_windows[f"tx{j}"][detail or "(no-name)"] += 1
        for (nm, detail), c in marker_names.most_common(30):
            print(f"  {c:5d} {nm:40s} {detail}")
        print("\n  inside transactions:")
        for tx, ctr in sorted(marker_windows.items()):
            print(f"    {tx}:")
            for k, v in ctr.most_common(15):
                print(f"      {v:4d} {k}")

    OUT.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()

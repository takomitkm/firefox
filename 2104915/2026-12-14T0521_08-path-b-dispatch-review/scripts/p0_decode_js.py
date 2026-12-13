#!/usr/bin/env python3
"""P0 step 3: decode parent GeckoMain JS frames inside tx3/tx4 + module markers."""
import json
from collections import Counter, defaultdict
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")
SYMS = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-parent-symbols.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation/analysis/p0-parent-js-raw.json")


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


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
    loc_i = ft_s.get("location", 0)
    impl_i = ft_s.get("implementation", 3)
    rel_i = ft_s.get("relevantForJS", 1)
    win_i = ft_s.get("innerWindowID", 2)
    line_i = ft_s.get("line", 4)
    col_i = ft_s.get("column", 5)

    def frame(fi):
        row = ft_d[fi]
        loc = s(row[loc_i]) if loc_i < len(row) else None
        impl = row[impl_i] if impl_i < len(row) else None
        is_js = impl is not None
        impl_s = s(impl) if is_js else None
        name = loc
        if not is_js and isinstance(loc, str) and loc.startswith("0x"):
            name = syms.get(loc, loc)
        return {
            "name": name,
            "is_js": is_js,
            "implementation": impl_s,
            "relevantForJS": bool(row[rel_i]) if rel_i < len(row) else False,
            "innerWindowID": row[win_i] if win_i < len(row) else 0,
            "line": s(row[line_i]) if line_i < len(row) else None,
            "column": s(row[col_i]) if col_i < len(row) else None,
        }

    def stack(si, limit=200):
        out = []
        seen = set()
        while isinstance(si, int) and 0 <= si < len(st_d) and si not in seen and len(out) < limit:
            seen.add(si)
            row = st_d[si]
            out.append(frame(row[st_s.get("frame", 1)]))
            si = row[st_s.get("prefix", 0)]
        return out

    # intervals from content process markers
    def intervals():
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
                    nm = s_local(t, r[sch.get("name", 0)])
                    if nm != "PContent::Msg_InitializeFamily":
                        continue
                    ts = r[sch.get("startTime", 1)] if r[sch.get("phase", 3)] == 2 else r[sch.get("endTime", 2)] if r[sch.get("phase", 3)] == 3 else None
                    (ss if r[sch.get("phase", 3)] == 2 else es).append(ts)
                if ss and es:
                    ss.sort(); es.sort()
                    return [(ss[i], es[i]) for i in range(min(len(ss), len(es)))]
        return []

    def s_local(t, i):
        st = t["stringTable"]
        return st[i] if isinstance(i, int) and 0 <= i < len(st) else str(i)

    ivs = intervals()
    print("intervals:", [(round(a, 3), round(b, 3)) for a, b in ivs])

    sam = parent["samples"]
    sam_s, sam_d = col(sam)
    time_i = sam_s.get("time", 1)
    stack_i = sam_s.get("stack", 0)
    cpu_i = sam_s.get("threadCPUDelta")

    result = {}
    for idx in (3, 4, 6):
        s0, s1 = ivs[idx - 1]
        samples = [r for r in sam_d if isinstance(r, list) and len(r) > time_i and isinstance(r[time_i], (int, float)) and s0 <= r[time_i] <= s1]
        js_funcs = Counter()
        js_impls = Counter()
        wins = Counter()
        samples_with_js = 0
        native_leaves = Counter()
        examples = []
        for r in samples:
            stk = stack(r[stack_i])
            js = [f for f in stk if f["is_js"]]
            if js:
                samples_with_js += 1
                for f in js:
                    js_funcs[(f["name"], f["line"], f["column"])] += 1
                    js_impls[f["implementation"]] += 1
                    wins[f["innerWindowID"]] += 1
            if stk:
                native_leaves[stk[0]["name"]] += 1
            if js and len(examples) < 5:
                examples.append({"time": r[time_i], "cpu_ns": r[cpu_i] if cpu_i is not None and cpu_i < len(r) else None,
                                 "js": js[:8], "leaf": stk[0]["name"] if stk else None})
        result[f"tx{idx}"] = {
            "start": s0, "end": s1, "samples": len(samples), "samples_with_js": samples_with_js,
            "js_functions": [{"name": k[0], "line": k[1], "column": k[2], "count": v} for k, v in js_funcs.most_common(40)],
            "implementations": dict(js_impls),
            "innerWindowID_counts": {str(k): v for k, v in wins.items()},
            "page_urls": {str(k): page_map.get(k, "UNKNOWN") for k in wins},
            "native_leaves": native_leaves.most_common(15),
            "examples": examples,
        }
        print(f"\n===== tx{idx} {s0:.3f}-{s1:.3f} samples={len(samples)} with_js={samples_with_js}")
        print("  JS impls:", dict(js_impls))
        print("  innerWindowIDs:", {k: page_map.get(k, "?") for k in wins})
        print("  top JS functions:")
        for k, v in js_funcs.most_common(15):
            print(f"    {v:4d}  {k[0]!r} line={k[1]} col={k[2]}")
        print("  top native leaves:")
        for k, v in native_leaves.most_common(8):
            print(f"    {v:4d}  {str(k)[:100]}")
        for ex in examples[:2]:
            print(f"  example t={ex['time']:.3f} cpu={ex['cpu_ns']}: JS frames {[ (f['name'], f['line'], page_map.get(f['innerWindowID'],'?')) for f in ex['js'][:5] ]}")

    OUT.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("\nwrote", OUT)

    # module markers
    print("\n=== module-related markers 350-900ms (parent GeckoMain) ===")
    m = parent.get("markers")
    if isinstance(m, dict) and "data" in m:
        sch = m["schema"]
        n_i, s_i, e_i, ph_i, d_i = sch.get("name", 0), sch.get("startTime", 1), sch.get("endTime", 2), sch.get("phase", 3), sch.get("data", 5)
        wanted = ("ChromeUtils.importESModule", "ModuleEvaluation", "ScriptLoadRequestList::AppendElement", "Perform microtasks")
        for r in m["data"]:
            if not isinstance(r, list):
                continue
            nm = s(r[n_i]) if isinstance(r[n_i], int) else str(r[n_i])
            if nm not in wanted:
                continue
            tm = r[s_i] if r[ph_i] == 2 else r[e_i] if r[ph_i] == 3 else r[s_i]
            if not isinstance(tm, (int, float)) or not (350 <= tm <= 900):
                continue
            data = r[d_i] if d_i < len(r) else None
            print(f"  {tm:8.3f} {nm:45s} data={json.dumps(data, ensure_ascii=False)[:300]}")


if __name__ == "__main__":
    main()

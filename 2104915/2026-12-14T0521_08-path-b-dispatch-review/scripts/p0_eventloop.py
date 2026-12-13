#!/usr/bin/env python3
"""P0/P4: parent GeckoMain event-loop markers inside tx3/tx4, JS block boundaries, tx3-end transition."""
import json
from collections import Counter, defaultdict
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")
SYMS = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-parent-symbols.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation/analysis/p0-eventloop.json")


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    syms = json.loads(SYMS.read_text(encoding="utf-8"))
    parent = next(t for t in d["threads"] if t.get("name") == "GeckoMain" and t.get("processType") == "default")
    strings = parent["stringTable"]

    def s(i):
        return strings[i] if isinstance(i, int) and 0 <= i < len(strings) else (i if isinstance(i, str) else None)

    ft_s, ft_d = col(parent["frameTable"])
    st_s, st_d = col(parent["stackTable"])
    loc_i, impl_i = ft_s.get("location", 0), ft_s.get("implementation", 3)

    def frame_name(fi):
        row = ft_d[fi]
        impl = row[impl_i] if impl_i < len(row) else None
        loc = s(row[loc_i]) if loc_i < len(row) else None
        if impl is not None:
            return ("JS:" + str(loc))
        if isinstance(loc, str) and loc.startswith("0x"):
            return syms.get(loc, loc)
        return str(loc)

    def stack(si, limit=80):
        out, seen = [], set()
        while isinstance(si, int) and 0 <= si < len(st_d) and si not in seen and len(out) < limit:
            seen.add(si)
            row = st_d[si]
            out.append(frame_name(row[st_s.get("frame", 1)]))
            si = row[st_s.get("prefix", 0)]
        return out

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
                    st = t["stringTable"]
                    nm = st[r[sch.get("name", 0)]] if isinstance(r[sch.get("name", 0)], int) else str(r[sch.get("name", 0)])
                    if nm != "PContent::Msg_InitializeFamily":
                        continue
                    ph = r[sch.get("phase", 3)]
                    ts = r[sch.get("startTime", 1)] if ph == 2 else r[sch.get("endTime", 2)] if ph == 3 else None
                    (ss if ph == 2 else es).append(ts)
                if ss and es:
                    ss.sort(); es.sort()
                    return [(ss[i], es[i]) for i in range(min(len(ss), len(es)))]
        return []

    ivs = intervals()
    sam_s, sam_d = col(parent["samples"])
    time_i, stack_i, cpu_i = sam_s.get("time", 1), sam_s.get("stack", 0), sam_s.get("threadCPUDelta")

    def is_js_engine(frames):
        text = " | ".join(f for f in frames if not f.startswith("JS:"))
        return any(k in text for k in ("js::frontend::", "js::Interpret", "js::jit::", "BytecodeEmitter", "JSScript::", "js::Native", "js::Call", "js::InternalCallOrConstruct", "js::RunScript", "js::Execute"))

    # 1) parent markers inside each transaction
    print("=== parent GeckoMain markers inside transactions (counts by name) ===")
    m = parent.get("markers")
    sch = m["schema"]
    n_i, s_i, e_i, ph_i = sch.get("name", 0), sch.get("startTime", 1), sch.get("endTime", 2), sch.get("phase", 3)
    rows = []
    for r in m["data"]:
        if not isinstance(r, list):
            continue
        nm = s(r[n_i]) if isinstance(r[n_i], int) else str(r[n_i])
        ph = r[ph_i]
        t0 = r[s_i] if isinstance(r[s_i], (int, float)) and r[s_i] > 0 else None
        t1 = r[e_i] if isinstance(r[e_i], (int, float)) and r[e_i] > 0 else None
        rows.append({"name": nm, "phase": ph, "start": t0, "end": t1})
    for idx in (3, 4, 6):
        a, b = ivs[idx - 1]
        ctr = Counter()
        for r in rows:
            t = r["start"] if r["start"] is not None else r["end"]
            if isinstance(t, (int, float)) and a <= t <= b:
                ctr[r["name"]] += 1
        print(f"\n tx{idx} {a:.2f}-{b:.2f}: {sum(ctr.values())} markers")
        for nm, c in ctr.most_common(25):
            print(f"   {c:5d} {nm}")
        # event-loop-ish subset
        el = {k: v for k, v in ctr.items() if any(x in k for x in ("IPC", "Perform microtasks", "TaskController", "DOMEvent", "SpinEventLoop", "ReceiveMessage", "MessageLoop"))}
        print("   event-loop-ish:", el)

    # 2) JS activity binned every 10 ms, 350-900 ms
    print("\n=== parent JS activity in 10 ms bins (350-900 ms) ===")
    bins = defaultdict(lambda: {"samples": 0, "js_frames": 0, "js_engine": 0, "cpu_ms": 0.0})
    for r in sam_d:
        if not isinstance(r, list) or len(r) <= time_i:
            continue
        tm = r[time_i]
        if not isinstance(tm, (int, float)) or not (350 <= tm <= 900):
            continue
        key = int(tm // 10) * 10
        b = bins[key]
        b["samples"] += 1
        frames = stack(r[stack_i])
        if any(f.startswith("JS:") for f in frames):
            b["js_frames"] += 1
        if is_js_engine(frames):
            b["js_engine"] += 1
        if cpu_i is not None and cpu_i < len(r) and isinstance(r[cpu_i], (int, float)) and r[cpu_i] > 0:
            b["cpu_ms"] += r[cpu_i] / 1e6
    print(" bin  samples  js_frames  js_engine  cpu_ms")
    for k in sorted(bins):
        b = bins[k]
        mark = ""
        for j, (a, bb) in enumerate(ivs, 1):
            if a <= k <= bb:
                mark = f"  <-- tx{j}"
        print(f" {k:4d}  {b['samples']:6d}  {b['js_frames']:8d}  {b['js_engine']:8d}  {b['cpu_ms']:6.2f}{mark}")

    # 3) transition at tx3 end: samples 655-685
    print("\n=== parent samples 655-685 ms (tx3 end at 667.435) ===")
    for r in sam_d:
        if not isinstance(r, list) or len(r) <= time_i:
            continue
        tm = r[time_i]
        if not isinstance(tm, (int, float)) or not (655 <= tm <= 685):
            continue
        frames = stack(r[stack_i])
        js = [f for f in frames if f.startswith("JS:")][:2]
        print(f"  {tm:8.3f} cpu={r[cpu_i] if cpu_i is not None and cpu_i < len(r) else None} leaf={frames[0][:80] if frames else '?'} js={js}")

    # 4) longest ChromeUtils.importESModule / ModuleEvaluation duration markers
    print("\n=== longest module-related markers (all time) ===")
    best = []
    for r in rows:
        if r["name"] in ("ChromeUtils.importESModule", "ModuleEvaluation", "ScriptLoadRequestList::AppendElement"):
            if r["start"] is not None and r["end"] is not None and r["end"] > r["start"]:
                best.append((r["end"] - r["start"], r["start"], r["name"], r["phase"]))
    best.sort(reverse=True)
    for dur, st, nm, ph in best[:15]:
        print(f"  dur={dur:8.3f} start={st:8.3f} {nm}")

    OUT.write_text(json.dumps({
        "tx_marker_counts": {f"tx{i}": dict(Counter(r["name"] for r in rows if isinstance((r["start"] if r["start"] is not None else r["end"]), (int, float)) and ivs[i - 1][0] <= (r["start"] if r["start"] is not None else r["end"]) <= ivs[i - 1][1])) for i in (3, 4, 6)},
        "js_activity_bins": {str(k): v for k, v in sorted(bins.items())},
        "top_module_markers": [{"duration": d0, "start": st, "name": nm} for d0, st, nm, _ in best[:30]],
    }, indent=1), encoding="utf-8")
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()

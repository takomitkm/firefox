#!/usr/bin/env python3
"""P0 step 2: survey JS frame metadata across all threads/processes + pages + sources."""
import json
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    print("=== top-level pages ===")
    for pg in d.get("pages", []):
        print(" ", pg)
    print("\n=== processes pages ===")
    for pi, p in enumerate(d.get("processes", [])):
        print(f" proc{pi}:", p.get("pages"))
    print("\n=== sources ===")
    src = d.get("sources")
    print("type:", type(src).__name__, "len:", len(src) if hasattr(src, "__len__") else "?")
    if isinstance(src, list):
        for s in src[:5]:
            print("  ", json.dumps(s)[:300])
    elif isinstance(src, dict):
        for k in list(src)[:5]:
            print("  ", k, "->", json.dumps(src[k])[:200])

    threads = []
    for i, t in enumerate(d.get("threads", [])):
        threads.append((f"top{i}", t))
    for pi, p in enumerate(d.get("processes", [])):
        for ti, t in enumerate(p.get("threads", [])):
            threads.append((f"proc{pi}/t{ti}", t))

    print("\n=== per-thread JS frame survey ===")
    for label, t in threads:
        ft = t.get("frameTable")
        if not isinstance(ft, dict) or "data" not in ft:
            continue
        schema, data = col(ft)
        impl_i = schema.get("implementation", 3)
        rel_i = schema.get("relevantForJS", 1)
        win_i = schema.get("innerWindowID", 2)
        n_js = 0
        n_rel = 0
        wins = set()
        for row in data:
            impl = row[impl_i] if impl_i < len(row) else None
            if impl is not None:
                n_js += 1
            if rel_i < len(row) and row[rel_i]:
                n_rel += 1
            if win_i < len(row) and row[win_i]:
                wins.add(row[win_i])
        has_func = "funcTable" in t
        has_res = "resourceTable" in t
        print(f" {label:10s} name={t.get('name')!r:14s} pid={t.get('pid')} frames={len(data)} js_frames={n_js} relevantForJS={n_rel} innerWindowIDs={sorted(wins)[:8]} funcTable={has_func} resourceTable={has_res}")

    print("\n=== parent GeckoMain marker names (top 60) ===")
    for t in d["threads"]:
        if t.get("name") != "GeckoMain" or t.get("processType") != "default":
            continue
        m = t.get("markers")
        if not isinstance(m, dict) or "data" not in m:
            continue
        strings = t["stringTable"]
        sch = m["schema"]
        n_i = sch.get("name", 0)
        from collections import Counter
        cnt = Counter()
        for row in m["data"]:
            if not isinstance(row, list):
                continue
            nm = strings[row[n_i]] if isinstance(row[n_i], int) else str(row[n_i])
            cnt[nm] += 1
        for nm, c in cnt.most_common(60):
            print(f"  {c:6d} {nm[:110]}")


if __name__ == "__main__":
    main()

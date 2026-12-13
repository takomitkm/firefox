#!/usr/bin/env python3
"""P1/P2 runtime: exhaustive search for family identity signals in cold_live_1 profile."""
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")
SYMS = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-parent-symbols.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/runtime-family-identity.json")


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    syms = json.loads(SYMS.read_text(encoding="utf-8"))
    result = {}

    # 1) Search all string tables for font-family-like strings / relevant markers
    print("=== string-table searches across all threads ===")
    threads = []
    for i, t in enumerate(d.get("threads", [])):
        threads.append((f"top{i}:{t.get('name')}:{t.get('pid')}", t))
    for pi, p in enumerate(d.get("processes", [])):
        for ti, t in enumerate(p.get("threads", [])):
            threads.append((f"proc{pi}/t{ti}:{t.get('name')}:{t.get('pid')}", t))

    patterns = {
        "family_index_hint": re.compile(r"family.{0,20}(index|#\d)|\bFam(ily)?\s*\d+\b", re.I),
        "generation_hint": re.compile(r"generation", re.I),
        "fontlist_log": re.compile(r"\(shared-fontlist\)|\(fontlist-cmap\)|fontlist\)", re.I),
        "cmapdata": re.compile(r"cmapdata", re.I),
        "known_font_names": re.compile(r"Arial|Segoe UI|Times New Roman|Courier New|Calibri|Cambria|Malgun Gothic|Microsoft YaHei|Noto|DejaVu|WenQuanYi|SimSun|MS Gothic", re.I),
    }
    hits = defaultdict(list)
    for label, t in threads:
        for si, s in enumerate(t.get("stringTable", [])):
            if not isinstance(s, str):
                continue
            for name, pat in patterns.items():
                if pat.search(s):
                    hits[name].append({"thread": label, "string_index": si, "text": s[:200]})
    for name, vals in hits.items():
        print(f"\n{name}: {len(vals)} hits")
        for v in vals[:12]:
            print("  ", v)
    result["string_table_hits"] = {k: v[:50] for k, v in hits.items()}

    # 2) All marker names containing font/family/cmap/dwrite
    print("\n=== marker names containing font/family/cmap/dwrite/initialize ===")
    markerhits = Counter()
    marker_examples = {}
    for label, t in threads:
        m = t.get("markers")
        if not isinstance(m, dict) or "data" not in m:
            continue
        sch = m["schema"]
        n_i, d_i = sch.get("name", 0), sch.get("data", 5)
        st = t["stringTable"]

        def s(i):
            return st[i] if isinstance(i, int) and 0 <= i < len(st) else str(i)

        for r in m["data"]:
            if not isinstance(r, list):
                continue
            nm = s(r[n_i])
            if re.search(r"font|family|cmap|dwrite|initialize", nm, re.I):
                markerhits[(label, nm)] += 1
                marker_examples.setdefault((label, nm), r[d_i] if d_i < len(r) else None)
    for k, c in markerhits.most_common(60):
        print(f"  {c:5d} {k[0]} :: {k[1][:100]}")
        ex = marker_examples[k]
        if ex:
            print("       example data:", json.dumps(ex, ensure_ascii=False)[:250])
    result["font_marker_hits"] = [{"thread": k[0], "name": k[1], "count": c} for k, c in markerhits.most_common(100)]

    # 3) MOZ_LOG-like text in any user marker data
    print("\n=== marker data dicts with fontlist/cmap keys ===")
    loglike = []
    for label, t in threads:
        m = t.get("markers")
        if not isinstance(m, dict) or "data" not in m:
            continue
        sch = m["schema"]
        d_i = sch.get("data", 5)
        for r in m["data"]:
            if not isinstance(r, list) or d_i >= len(r):
                continue
            data = r[d_i]
            if isinstance(data, dict):
                txt = json.dumps(data, ensure_ascii=False)
                if re.search(r"shared-fontlist|fontlist-cmap|cmapdata|fontinit|family.*added face", txt, re.I):
                    loglike.append({"thread": label, "data": txt[:300]})
    for x in loglike[:20]:
        print("  ", x)
    result["loglike_marker_data"] = loglike[:50]

    # 4) Does meta have any log/pref info?
    print("\n=== meta configuration (all processes) ===")
    metas = {"parent": d["meta"].get("configuration")}
    for pi, p in enumerate(d["processes"]):
        metas[f"proc{pi}"] = (p.get("meta") or {}).get("configuration")
    for k, v in metas.items():
        print(f"  {k}: {v}")
    result["meta_configurations"] = metas

    OUT.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()

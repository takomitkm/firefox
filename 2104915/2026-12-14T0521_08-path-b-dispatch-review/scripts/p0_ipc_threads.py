#!/usr/bin/env python3
"""P0/P4: verify which threads actually record IPC markers; check flow duplication."""
import json
from collections import Counter
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")


def s(t, i):
    st = t["stringTable"]
    return st[i] if isinstance(i, int) and 0 <= i < len(st) else i


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    threads = []
    for i, t in enumerate(d.get("threads", [])):
        threads.append((f"top{i}:{t.get('processType')}/{t.get('name')}:{t.get('pid')}", t))
    for pi, p in enumerate(d.get("processes", [])):
        for ti, t in enumerate(p.get("threads", [])):
            threads.append((f"proc{pi}/t{ti}:{t.get('processType')}/{t.get('name')}:{t.get('pid')}", t))

    print("=== IPC marker counts by thread/side/direction ===")
    for label, t in threads:
        m = t.get("markers")
        if not isinstance(m, dict) or "data" not in m:
            continue
        schm = m["schema"]
        n_i, d_i = schm.get("name", 0), schm.get("data", 5)
        c = Counter()
        sample_types = Counter()
        for r in m["data"]:
            if not isinstance(r, list):
                continue
            if s(t, r[n_i]) != "IPC":
                continue
            data = r[d_i] if d_i < len(r) else None
            if not isinstance(data, dict):
                continue
            c[(data.get("side"), data.get("direction"))] += 1
            sample_types[(data.get("side"), data.get("direction"), data.get("messageType"))] += 1
        if not c:
            continue
        print(f"\n {label}  total={sum(c.values())}")
        for k, v in c.most_common():
            print(f"    {v:5d} side={k[0]} dir={k[1]}")
        print("    sample types:")
        for k, v in sample_types.most_common(8):
            print(f"      {v:4d} {k}")

    # Find a specific message and see if it appears in both parent and content threads
    print("\n=== PWindowGlobal::Msg_SetClientInfo markers per thread, 460-670 ms ===")
    for label, t in threads:
        m = t.get("markers")
        if not isinstance(m, dict) or "data" not in m:
            continue
        schm = m["schema"]
        n_i, d_i = schm.get("name", 0), schm.get("data", 5)
        c = Counter()
        for r in m["data"]:
            if not isinstance(r, list):
                continue
            if s(t, r[n_i]) != "IPC":
                continue
            data = r[d_i] if d_i < len(r) else None
            if not isinstance(data, dict):
                continue
            if data.get("messageType") != "PWindowGlobal::Msg_SetClientInfo":
                continue
            tm = data.get("startTime")
            if isinstance(tm, (int, float)) and 460 <= tm <= 670:
                c[(data.get("side"), data.get("direction"), round(tm, 3))] += 1
        if c:
            print(f"  {label}: {list(c.items())[:8]}")


if __name__ == "__main__":
    main()

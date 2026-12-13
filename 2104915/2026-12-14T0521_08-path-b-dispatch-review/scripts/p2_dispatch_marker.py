#!/usr/bin/env python3
"""P2: locate parent-side dispatch markers for PContent::Msg_InitializeFamily + sync sends."""
import json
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

    print("=== all IPC markers whose messageType mentions InitializeFamily ===")
    for label, t in threads:
        m = t.get("markers")
        if not isinstance(m, dict) or "data" not in m:
            continue
        schm = m["schema"]
        n_i, d_i = schm.get("name", 0), schm.get("data", 5)
        for r in m["data"]:
            if not isinstance(r, list):
                continue
            if s(t, r[n_i]) != "IPC":
                continue
            data = r[d_i] if d_i < len(r) else None
            if not isinstance(data, dict):
                continue
            mt = data.get("messageType") or ""
            if "InitializeFamily" not in str(mt):
                continue
            print(f"  {label}: {json.dumps(data, ensure_ascii=False)}")

    print("\n=== sync=true IPC markers inside tx3/tx4 (main-thread sends) ===")
    # intervals
    ivs = None
    for p in d["processes"]:
        for t in p.get("threads", []):
            m = t.get("markers")
            if not isinstance(m, dict) or "data" not in m:
                continue
            schm = m["schema"]
            ss, es = [], []
            for r in m["data"]:
                if not isinstance(r, list):
                    continue
                if s(t, r[schm.get("name", 0)]) != "PContent::Msg_InitializeFamily":
                    continue
                ph = r[schm.get("phase", 3)]
                ts = r[schm.get("startTime", 1)] if ph == 2 else r[schm.get("endTime", 2)] if ph == 3 else None
                if isinstance(ts, (int, float)) and ts > 0:
                    (ss if ph == 2 else es).append(ts)
            if ss and es:
                ss.sort(); es.sort()
                ivs = [(ss[i], es[i]) for i in range(min(len(ss), len(es)))]
                break
        if ivs:
            break
    print("intervals:", [(round(a, 3), round(b, 3)) for a, b in ivs])

    parent = next(t for t in d["threads"] if t.get("name") == "GeckoMain" and t.get("processType") == "default")
    m = parent["markers"]
    schm = m["schema"]
    n_i, d_i = schm.get("name", 0), schm.get("data", 5)
    for idx in (3, 4):
        a, b = ivs[idx - 1]
        print(f"\n tx{idx} {a:.2f}-{b:.2f}: sync sends with threadId (main-thread origin):")
        rows = []
        for r in m["data"]:
            if not isinstance(r, list):
                continue
            if s(parent, r[n_i]) != "IPC":
                continue
            data = r[d_i] if d_i < len(r) else None
            if not isinstance(data, dict):
                continue
            tm = data.get("startTime")
            if not isinstance(tm, (int, float)) or not (a <= tm <= b):
                continue
            if data.get("sync") is True and "threadId" not in data:
                rows.append(data)
        for data in rows[:15]:
            print("   ", json.dumps(data, ensure_ascii=False))
        print(f"   total main-thread sync sends in window: {len(rows)}")


if __name__ == "__main__":
    main()

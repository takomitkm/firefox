#!/usr/bin/env python3
"""P4: inspect IPC marker payload keys to detect origin-thread re-attribution."""
import json
from collections import Counter
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    parent = next(t for t in d["threads"] if t.get("name") == "GeckoMain" and t.get("processType") == "default")
    strings = parent["stringTable"]

    def s(i):
        return strings[i] if isinstance(i, int) and 0 <= i < len(strings) else i

    ivs = None
    for p in d["processes"]:
        for t in p.get("threads", []):
            m = t.get("markers")
            if not isinstance(m, dict) or "data" not in m:
                continue
            schm = m["schema"]
            tst = t["stringTable"]

            def n(i):
                return tst[i] if isinstance(i, int) and 0 <= i < len(tst) else str(i)

            ss, es = [], []
            for r in m["data"]:
                if not isinstance(r, list):
                    continue
                if n(r[schm.get("name", 0)]) != "PContent::Msg_InitializeFamily":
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

    m = parent["markers"]
    schm = m["schema"]
    n_i, d_i = schm.get("name", 0), schm.get("data", 5)

    print("=== all distinct IPC payload key sets ===")
    keysets = Counter()
    for r in m["data"]:
        if not isinstance(r, list):
            continue
        if s(r[n_i]) != "IPC":
            continue
        data = r[d_i] if d_i < len(r) else None
        if isinstance(data, dict):
            keysets[tuple(sorted(data.keys()))] += 1
    for k, v in keysets.most_common(10):
        print(f"  {v:5d} {k}")

    print("\n=== receiving markers inside tx3: payload details (first 20) ===")
    a, b = ivs[2]
    shown = 0
    cnt_origin = Counter()
    for r in m["data"]:
        if not isinstance(r, list):
            continue
        if s(r[n_i]) != "IPC":
            continue
        data = r[d_i] if d_i < len(r) else None
        if not isinstance(data, dict):
            continue
        if data.get("direction") != "receiving":
            continue
        tm = data.get("startTime")
        if not isinstance(tm, (int, float)) or not (a <= tm <= b):
            continue
        cnt_origin[("originThreadId" in data, data.get("side"), data.get("messageType"))] += 1
        if shown < 20:
            print(" ", json.dumps(data, ensure_ascii=False))
            shown += 1
    print("\n=== originThreadId presence summary inside tx3 (receiving) ===")
    for k, v in cnt_origin.most_common(15):
        print(f"  {v:4d} has_origin={k[0]} side={k[1]} {k[2]}")

    print("\n=== sending markers inside tx3 with/without originThreadId ===")
    c2 = Counter()
    for r in m["data"]:
        if not isinstance(r, list):
            continue
        if s(r[n_i]) != "IPC":
            continue
        data = r[d_i] if d_i < len(r) else None
        if not isinstance(data, dict) or data.get("direction") != "sending":
            continue
        tm = data.get("startTime")
        if not isinstance(tm, (int, float)) or not (a <= tm <= b):
            continue
        c2[("originThreadId" in data, data.get("side"), data.get("messageType"))] += 1
    for k, v in c2.most_common(15):
        print(f"  {v:4d} has_origin={k[0]} side={k[1]} {k[2]}")


if __name__ == "__main__":
    main()

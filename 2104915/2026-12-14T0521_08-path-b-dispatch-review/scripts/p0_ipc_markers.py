#!/usr/bin/env python3
"""P0/P4: decode IPC markers inside tx3/tx4 (direction/message), plus IPC marker schema."""
import json
from collections import Counter
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    parent = next(t for t in d["threads"] if t.get("name") == "GeckoMain" and t.get("processType") == "default")
    strings = parent["stringTable"]

    def s(i):
        return strings[i] if isinstance(i, int) and 0 <= i < len(strings) else (i if isinstance(i, str) else None)

    # marker schema for IPC
    print("=== markerSchema entries mentioning IPC ===")
    for sch in d["meta"].get("markerSchema", []):
        if "ipc" in json.dumps(sch).lower():
            print(json.dumps(sch, indent=1)[:2500])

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
                st = t["stringTable"]
                nm = st[r[schm.get("name", 0)]] if isinstance(r[schm.get("name", 0)], int) else str(r[schm.get("name", 0)])
                if nm != "PContent::Msg_InitializeFamily":
                    continue
                ph = r[schm.get("phase", 3)]
                ts = r[schm.get("startTime", 1)] if ph == 2 else r[schm.get("endTime", 2)] if ph == 3 else None
                (ss if ph == 2 else es).append(ts)
            if ss and es:
                ss.sort(); es.sort()
                ivs = [(ss[i], es[i]) for i in range(min(len(ss), len(es)))]
                break
        if ivs:
            break

    m = parent["markers"]
    schm = m["schema"]
    n_i, s_i, e_i, ph_i, d_i = schm.get("name", 0), schm.get("startTime", 1), schm.get("endTime", 2), schm.get("phase", 3), schm.get("data", 5)

    for idx in (3, 4):
        a, b = ivs[idx - 1]
        print(f"\n=== IPC markers inside tx{idx} ({a:.2f}-{b:.2f}) ===")
        cnt = Counter()
        examples = []
        for r in m["data"]:
            if not isinstance(r, list):
                continue
            nm = s(r[n_i]) if isinstance(r[n_i], int) else str(r[n_i])
            if nm != "IPC":
                continue
            ph = r[ph_i]
            t0 = r[s_i] if isinstance(r[s_i], (int, float)) and r[s_i] > 0 else None
            t1 = r[e_i] if isinstance(r[e_i], (int, float)) and r[e_i] > 0 else None
            t = t0 if t0 is not None else t1
            if not isinstance(t, (int, float)) or not (a <= t <= b):
                continue
            data = r[d_i] if d_i < len(r) else None
            # decode string indices inside data (shallow)
            dec = {}
            if isinstance(data, dict):
                for k, v in data.items():
                    dec[k] = s(v) if isinstance(v, int) and not isinstance(v, bool) else v
            cnt[(dec.get("direction"), dec.get("message"), dec.get("send") if "send" in dec else None)] += 1
            if len(examples) < 8:
                examples.append({"t": t, "phase": ph, "data": dec})
        for k, c in cnt.most_common(20):
            print(f"  {c:4d} direction={k[0]} message={str(k[1])[:70]}")
        print("  examples:")
        for ex in examples:
            print("   ", json.dumps(ex, ensure_ascii=False)[:300])


if __name__ == "__main__":
    main()

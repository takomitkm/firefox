#!/usr/bin/env python3
"""P0/P4: raw IPC marker payloads + per-protocol receiving counts inside tx3/tx4."""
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

            def tsname(i):
                return tst[i] if isinstance(i, int) and 0 <= i < len(tst) else str(i)

            ss, es = [], []
            for r in m["data"]:
                if not isinstance(r, list):
                    continue
                if tsname(r[schm.get("name", 0)]) != "PContent::Msg_InitializeFamily":
                    continue
                ph = r[schm.get("phase", 3)]
                ts = r[schm.get("startTime", 1)] if ph == 2 else r[schm.get("endTime", 2)] if ph == 3 else None
                if not isinstance(ts, (int, float)) or ts <= 0:
                    continue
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

    print("=== 2 raw IPC marker payloads ===")
    shown = 0
    for r in m["data"]:
        if not isinstance(r, list):
            continue
        if s(r[n_i]) != "IPC":
            continue
        print("row:", r)
        print("data:", json.dumps(r[d_i], ensure_ascii=False)[:800])
        shown += 1
        if shown >= 2:
            break

    for idx in (3, 4):
        a, b = ivs[idx - 1]
        print(f"\n=== tx{idx} receiving-side IPC by protocol (side=parent,direction=receiving) ===")
        cnt = Counter()
        sends = Counter()
        durs = []
        for r in m["data"]:
            if not isinstance(r, list):
                continue
            if s(r[n_i]) != "IPC":
                continue
            data = r[d_i] if d_i < len(r) else None
            if not isinstance(data, dict):
                continue
            t0 = data.get("startTime")
            t1 = data.get("endTime")
            t = t0 if isinstance(t0, (int, float)) and t0 > 0 else t1
            if not isinstance(t, (int, float)) or not (a <= t <= b):
                continue
            mt = data.get("messageType")
            side = data.get("side")
            direction = data.get("direction")
            if direction == "receiving":
                cnt[(side, mt)] += 1
            else:
                sends[(side, mt)] += 1
            if isinstance(t0, (int, float)) and isinstance(t1, (int, float)) and t1 > t0:
                durs.append((t1 - t0, t0, mt, direction))
        for k, c in cnt.most_common(25):
            print(f"  {c:4d} side={k[0]} recv {k[1]}")
        print("  top sends:")
        for k, c in sends.most_common(10):
            print(f"  {c:4d} side={k[0]} send {k[1]}")
        durs.sort(reverse=True)
        print("  longest-duration IPC markers inside:")
        for dur, st, mt, dr in durs[:10]:
            print(f"    {dur:8.3f}ms start={st:8.3f} {dr} {mt}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Decode StartCmapLoading IPC markers and correlate with LoadCmapsRunnable start."""
import json
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/startcmaploading-markers.json")


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    rows = []
    for p in d["processes"]:
        for t in p.get("threads", []):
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
                if s(r[n_i]) != "IPC":
                    continue
                data = r[d_i] if d_i < len(r) else None
                if not isinstance(data, dict):
                    continue
                mt = str(data.get("messageType"))
                if "CmapLoading" not in mt:
                    continue
                rows.append({"thread": f"{t.get('name')}:{t.get('pid')}", "time": data.get("startTime"),
                             "direction": data.get("direction"), "side": data.get("side"),
                             "phase": data.get("phase"), "type": mt, "seq": data.get("messageSeqno"),
                             "sync": data.get("sync")})
    rows.sort(key=lambda x: x["time"] or 0)
    for r in rows:
        print(r)
    OUT.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()

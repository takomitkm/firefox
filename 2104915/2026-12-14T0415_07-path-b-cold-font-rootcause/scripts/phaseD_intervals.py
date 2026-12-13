#!/usr/bin/env python3
"""Phase D: decode exact IPC intervals for all six GHA profiles and build comparison table."""
import json
from pathlib import Path

BASE = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseD-all-intervals.json")


def intervals(prof):
    for p in prof["processes"]:
        for t in p.get("threads", []):
            m = t.get("markers")
            if not isinstance(m, dict) or "data" not in m:
                continue
            s_i, e_i, n_i, ph_i = m["schema"]["startTime"], m["schema"]["endTime"], m["schema"]["name"], m["schema"]["phase"]
            ss, es = [], []
            for r in m["data"]:
                if not isinstance(r, list) or len(r) <= ph_i:
                    continue
                nm = t["stringTable"][r[n_i]] if isinstance(r[n_i], int) else str(r[n_i])
                if nm != "PContent::Msg_InitializeFamily":
                    continue
                ts = r[s_i] if r[ph_i] == 2 else r[e_i] if r[ph_i] == 3 else None
                (ss if r[ph_i] == 2 else es).append(ts)
            if ss and es:
                ss.sort(); es.sort()
                n = min(len(ss), len(es))
                return [{"start": ss[i], "end": es[i], "duration": es[i] - ss[i]} for i in range(n)]
    return []


def main():
    result = {}
    for case in ("live", "repro"):
        d = BASE / f"font-cold-{case}"
        for i in (1, 2, 3):
            name = f"cold_{case}_{i}"
            prof = json.loads((d / f"profile-{name}.json").read_text(encoding="utf-8"))
            iv = intervals(prof)
            run = json.loads((d / f"run-{name}.json").read_text(encoding="utf-8"))
            result[name] = {
                "profile_meta": {"startTime": prof["meta"]["startTime"], "interval": prof["meta"]["interval"],
                                 "updateChannel": prof["meta"].get("updateChannel")},
                "run": {"wall": run["wall"], "rc": run["rc"]},
                "ipc_count": len(iv),
                "total_ipc_ms": sum(x["duration"] for x in iv),
                "max_ipc_ms": max((x["duration"] for x in iv), default=0),
                "intervals": iv,
            }
            r = result[name]
            print(f"{name:14s} n={r['ipc_count']} total={r['total_ipc_ms']:.3f}ms max={r['max_ipc_ms']:.3f}ms wall={run['wall']}s")
            for j, x in enumerate(iv, 1):
                print(f"   tx{j}: {x['start']:.3f}-{x['end']:.3f} = {x['duration']:.3f}ms")
    OUT.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()

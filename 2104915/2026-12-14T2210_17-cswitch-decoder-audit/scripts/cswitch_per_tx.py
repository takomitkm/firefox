#!/usr/bin/env python3
"""Per-TX CSwitch analysis for parent GeckoMain (30480) from the decoded
raw Classic-Thread-provider payload in analysis/cswitch-thread-provider.json.

Empirically validated 28-byte payload layout for Thread GUID {3d6fa8d1..},
opcode 36/version 5 (CSwitch) — verified on 8950 parent-GM switch-outs:
  word0 OldThreadId, word1 NewThreadId, word4 OldThreadState,
  word6 OldThreadWaitReason-ish small enum, word5 a large/negative field
  (not the classic WaitReason; keep it raw and do not over-interpret).
We report word4+word6 conservatively and label the exact enum as NOT VERIFIED
where the source schema is unavailable (TDH returned ERROR_NOT_FOUND for this
classic provider; PerfView/WPA/xperf are not installed).
"""
import csv
import datetime as dt
import json
import struct
from collections import Counter
from pathlib import Path

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
d = json.loads((WS / "analysis/cswitch-thread-provider.json").read_text(encoding="utf-8"))
ff = list(csv.DictReader((WS / "etl/dp5-parsed/firefox_events.csv").open(encoding="utf-8-sig")))
ipf = [r for r in ff if r.get("MarkerName") == "PContent::Msg_InitializeFamily"
       and r["ProcessId"] == "11248"]
st = sorted((r for r in ipf if r["Phase"] == "2"), key=lambda r: r["SystemTime"])
en = sorted((r for r in ipf if r["Phase"] == "3"), key=lambda r: r["SystemTime"])


def P(x):
    return dt.datetime.fromisoformat(x)


wins = [(P(a["SystemTime"]), P(b["SystemTime"]), i)
        for i, (a, b) in enumerate(zip(st, en), 1)]


def words(r):
    b = bytes.fromhex(r["raw"])
    return struct.unpack("<7I", b)


out = []
for s, e, i in wins:
    so = [r for r in d["parent_gm_out"] if s <= P(r["time"]) <= e]
    si = [r for r in d["parent_gm_in"] if s <= P(r["time"]) <= e]
    states = Counter(words(r)[4] for r in so)
    reasons = Counter(words(r)[6] for r in so)
    word5 = Counter(words(r)[5] for r in so)
    out.append({"tx": i, "window": [s.isoformat(), e.isoformat()],
                "parent_gm_switched_out": len(so),
                "parent_gm_switched_in": len(si),
                "old_state_word4": dict(states),
                "reason_candidate_word6": dict(reasons),
                "word5_unnamed": dict(word5),
                "first_out_times": [r["time"] for r in so[:3]],
                "first_in_times": [r["time"] for r in si[:3]]})
    print(f"tx{i}: out={len(so)} in={len(si)} states={dict(states)} reason_word6={dict(reasons)}")
(WS / "analysis" / "cswitch-per-tx.json").write_text(
    json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
print("wrote analysis/cswitch-per-tx.json")

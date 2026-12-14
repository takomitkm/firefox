#!/usr/bin/env python3
"""Decode raw CSwitch payloads using the AUTHORITATIVE PerfView layout.

Source: microsoft/perfview src/TraceEvent/Parsers/KernelTraceEventParser.cs:
  CSwitchTraceData (around line 4310):
    NewThreadID     = header ThreadID (== int32 at payload offset 0, which tracerpt lost)
    OldThreadID     = GetInt32At(4)
    NewThreadPriority = byte[8]; OldThreadPriority = byte[9]
    NewThreadQuantum  = byte[10]; OldThreadQuantum = byte[11]
    OldThreadWaitReason = byte[0xc]  (KERNEL ThreadWaitReason enum)
    OldThreadWaitMode   = byte[0xd]  (0=NonSwap,1=Swappable)
    OldThreadState      = byte[0xe]  (KERNEL ThreadState enum)
    OldThreadWaitIdealProcessor = byte[15]
    NewThreadWaitTime   = GetInt32At(16)

Our raw events are 28-byte BinaryEventData; tracerpt put NewThreadId at dword0
(header TID was 4294967295 sentinel), OldThreadId at dword1.

ThreadWaitReason (winnt.h):
 0 Executive, 1 Alertable, 2 UserRequest, 3 EventPairLow, 4 EventPairHigh,
 5 ExecutionDelay, 6 Suspended, 7 UserRequest(rep), 8 LpcReceive, 9 LpcReply,
 10 VirtualMemory, 11 PageIn, 12 PageOut, 13 DeferredRead, 14 Execute,
 15 DelayExecution, 16 Suspended, 17 Wake, 18 Unknown ...
ThreadState (KERNEL): 0 Initialized, 1 Ready, 2 Running, 3 Standby, 4 Terminated,
 5 Waiting, 6 Transition, 7 Unknown ...
"""
import csv
import datetime as dt
import json
import struct
from collections import Counter
from pathlib import Path

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
d = json.loads((WS / "analysis/cswitch-thread-provider.json").read_text(encoding="utf-8"))
WR = {0: "Executive", 1: "Alertable", 2: "UserRequest", 3: "EventPairLow",
      4: "EventPairHigh", 5: "ExecutionDelay", 6: "Suspended", 7: "UserRequest",
      8: "LpcReceive", 9: "LpcReply", 10: "VirtualMemory", 11: "PageIn",
      12: "PageOut", 13: "DeferredRead", 14: "Execute", 15: "DelayExecution",
      16: "Suspended", 17: "Wake"}
ST = {0: "Initialized", 1: "Ready", 2: "Running", 3: "Standby", 4: "Terminated",
      5: "Waiting", 6: "Transition", 7: "Unknown"}
PARENT_GM = 30480
CONTENT_GM = 28740


def decode(r):
    b = bytes.fromhex(r["raw"])
    new_tid = struct.unpack_from("<I", b, 0)[0]
    old_tid = struct.unpack_from("<I", b, 4)[0]
    return {"time": r["time"], "new_tid": new_tid, "old_tid": old_tid,
            "new_prio": b[8], "old_prio": b[9],
            "wait_reason_raw": b[12], "wait_reason": WR.get(b[12], f"code{b[12]}"),
            "wait_mode": b[13], "old_state_raw": b[14],
            "old_state": ST.get(b[14], f"code{b[14]}"),
            "new_wait_time": struct.unpack_from("<I", b, 16)[0],
            "raw": r["raw"]}


def P(x):
    return dt.datetime.fromisoformat(x)


# all decoded events with correct old/new roles
all_ev = [decode(r) for r in d["parent_gm_out"]] + [decode(r) for r in d["parent_gm_in"]] \
         + [decode(r) for r in d["content_gm_out"]] + [decode(r) for r in d["content_gm_in"]]
# dedupe by raw
seen = {}
for e in all_ev:
    seen[e["raw"]] = e
all_ev = list(seen.values())

parent_out = [e for e in all_ev if e["old_tid"] == PARENT_GM]
parent_in = [e for e in all_ev if e["new_tid"] == PARENT_GM]
content_out = [e for e in all_ev if e["old_tid"] == CONTENT_GM]
content_in = [e for e in all_ev if e["new_tid"] == CONTENT_GM]

print("CORRECTED counts (PerfView layout):")
print("  parent GM switched OUT (old_tid=30480):", len(parent_out))
print("  parent GM switched IN  (new_tid=30480):", len(parent_in))
print("  content GM switched OUT:", len(content_out), " switched IN:", len(content_in))
for label, arr in (("parent OUT", parent_out), ("parent IN", parent_in)):
    print(f"  {label} wait_reason:", Counter(e["wait_reason"] for e in arr).most_common(10))
    print(f"  {label} old_state:", Counter(e["old_state"] for e in arr).most_common())

# per-TX
ff = list(csv.DictReader((WS / "etl/dp5-parsed/firefox_events.csv").open(encoding="utf-8-sig")))
ipf = [r for r in ff if r.get("MarkerName") == "PContent::Msg_InitializeFamily"
       and r["ProcessId"] == "11248"]
st = sorted((r for r in ipf if r["Phase"] == "2"), key=lambda r: r["SystemTime"])
en = sorted((r for r in ipf if r["Phase"] == "3"), key=lambda r: r["SystemTime"])
wins = [(P(a["SystemTime"]), P(b["SystemTime"]), i)
        for i, (a, b) in enumerate(zip(st, en), 1)]
per_tx = []
for s, e, i in wins:
    po = [x for x in parent_out if s <= P(x["time"]) <= e]
    pi = [x for x in parent_in if s <= P(x["time"]) <= e]
    rec = {"tx": i, "parent_out": len(po), "parent_in": len(pi),
           "out_reasons": dict(Counter(x["wait_reason"] for x in po)),
           "out_states": dict(Counter(x["old_state"] for x in po)),
           "out_wait_time_ms_max": max([x["new_wait_time"] / 10000 for x in po], default=0)}
    per_tx.append(rec)
    print(f"  tx{i}: out={len(po)} in={len(pi)} reasons={rec['out_reasons']} "
          f"states={rec['out_states']} max_new_wait={rec['out_wait_time_ms_max']:.3f}ms")

(WS / "analysis" / "cswitch-per-tx-corrected.json").write_text(
    json.dumps({"layout_source": "PerfView KernelTraceEventParser.cs CSwitchTraceData ~4310",
                "per_tx": per_tx,
                "parent_out_sample": parent_out[:5],
                "parent_in_sample": parent_in[:5]}, indent=1, ensure_ascii=False), encoding="utf-8")
print("wrote analysis/cswitch-per-tx-corrected.json")

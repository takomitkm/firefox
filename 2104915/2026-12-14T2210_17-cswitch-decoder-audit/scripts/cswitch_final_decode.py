#!/usr/bin/env python3
"""FINAL CSwitch decode — authoritative PerfView MOF schema.

Source: microsoft/perfview src/TraceEvent/Parsers/kerneltraceeventparser.mof
  class CSwitch_V1:Thread_V1, EventType(36), EventTypeName("CSwitch"):
    NewThreadId uint32 @0; OldThreadId uint32 @4;
    sint8 @8  NewThreadPriority; @9 OldThreadPriority;
    sint8 @10 NewThreadQuantum;  @11 OldThreadQuantum;
    sint8 @12 OldThreadWaitReason; @13 OldThreadWaitMode;
    sint8 @14 OldThreadState;    @15 OldThreadWaitIdealProcessor;
    uint32 @16 NewThreadWaitTime.
Our tracerpt `<BinaryEventData>` is 28 bytes; first 20 bytes follow this layout;
bytes 20..27 are version-specific reserved extension (never interpreted).

Modern KERNEL ThreadWaitReason enum (winnt.h / ntoskrnl):
 0 Executive, 1 Alertable, 2 UserRequest, 3 EventPairLow, 4 EventPairHigh,
 5 ExecutionDelay, 6 Suspended, 7 UserRequest, 8 LpcReceive, 9 LpcReply,
 10 VirtualMemory, 11 PageIn, 12 PageOut, 13 DeferredRead, 14 Execute,
 15 DelayExecution, 16 Suspended, 17 Wake, 18 Unknown;
 extended codes (>=19) are not in older headers — report numerically.
ThreadState: 0 Initialized, 1 Ready, 2 Running, 3 Standby, 4 Terminated,
 5 Waiting, 6 Transition, 7 Standby/Unknown.
"""
import csv
import datetime as dt
import json
import struct
from collections import Counter
from pathlib import Path

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
d = json.loads((WS / "analysis/cswitch-thread-provider.json").read_text(encoding="utf-8"))
WR = {0:"Executive",1:"Alertable",2:"UserRequest",3:"EventPairLow",4:"EventPairHigh",
      5:"ExecutionDelay",6:"Suspended",7:"UserRequest",8:"LpcReceive",9:"LpcReply",
      10:"VirtualMemory",11:"PageIn",12:"PageOut",13:"DeferredRead",14:"Execute",
      15:"DelayExecution",16:"Suspended",17:"Wake",18:"Unknown"}
ST = {0:"Initialized",1:"Ready",2:"Running",3:"Standby",4:"Terminated",5:"Waiting",
      6:"Transition",7:"Standby"}
PARENT_GM, CONTENT_GM = 30480, 28740


def decode(r):
    b = bytes.fromhex(r["raw"])
    return {"time": r["time"],
            "new_tid": struct.unpack_from("<I", b, 0)[0],
            "old_tid": struct.unpack_from("<I", b, 4)[0],
            "new_prio": struct.unpack_from("<b", b, 8)[0],
            "old_prio": struct.unpack_from("<b", b, 9)[0],
            "wait_reason": struct.unpack_from("<b", b, 12)[0],
            "wait_reason_name": WR.get(struct.unpack_from("<b", b, 12)[0],
                                       f"ext{struct.unpack_from('<b',b,12)[0]}"),
            "wait_mode": struct.unpack_from("<b", b, 13)[0],
            "old_state": struct.unpack_from("<b", b, 14)[0],
            "old_state_name": ST.get(struct.unpack_from("<b", b, 14)[0],
                                     f"code{struct.unpack_from('<b',b,14)[0]}"),
            "new_wait_time_qpc": struct.unpack_from("<I", b, 16)[0],
            "raw": r["raw"]}


def P(x): return dt.datetime.fromisoformat(x)

all_ev = {}
for key in ("parent_gm_out","parent_gm_in","content_gm_out","content_gm_in"):
    for r in d[key]:
        e = decode(r)
        all_ev[e["raw"]] = e
all_ev = list(all_ev.values())
po = [e for e in all_ev if e["old_tid"] == PARENT_GM]
pi = [e for e in all_ev if e["new_tid"] == PARENT_GM]
co = [e for e in all_ev if e["old_tid"] == CONTENT_GM]
ci = [e for e in all_ev if e["new_tid"] == CONTENT_GM]
print("parent GM switched OUT:", len(po), " IN:", len(pi))
print("content GM switched OUT:", len(co), " IN:", len(ci))
for lab, arr in (("parent OUT", po), ("parent IN", pi)):
    print(lab, "wait reasons:", Counter(e["wait_reason_name"] for e in arr).most_common(12))
    print(lab, "old states  :", Counter(e["old_state_name"] for e in arr).most_common())

ff = list(csv.DictReader((WS / "etl/dp5-parsed/firefox_events.csv").open(encoding="utf-8-sig")))
ipf = [r for r in ff if r.get("MarkerName") == "PContent::Msg_InitializeFamily"
       and r["ProcessId"] == "11248"]
st = sorted((r for r in ipf if r["Phase"] == "2"), key=lambda r: r["SystemTime"])
en = sorted((r for r in ipf if r["Phase"] == "3"), key=lambda r: r["SystemTime"])
wins = [(P(a["SystemTime"]), P(b["SystemTime"]), i)
        for i, (a, b) in enumerate(zip(st, en), 1)]
per = []
for s, e, i in wins:
    out = [x for x in po if s <= P(x["time"]) <= e]
    inn = [x for x in pi if s <= P(x["time"]) <= e]
    rec = {"tx": i, "parent_out": len(out), "parent_in": len(inn),
           "out_reasons": dict(Counter(x["wait_reason_name"] for x in out)),
           "out_states": dict(Counter(x["old_state_name"] for x in out)),
           "out_wait_reason_detail": dict(Counter(x["wait_reason"] for x in out)),
           "max_wait_time_ms_if_qpc10m": max([x["new_wait_time_qpc"]/10000 for x in out], default=0)}
    per.append(rec)
    print(f"tx{i}: out={len(out)} in={len(inn)} reasons={rec['out_reasons']} states={rec['out_states']}")
(WS / "analysis" / "cswitch-final.json").write_text(
    json.dumps({"schema_source": "PerfView kerneltraceeventparser.mof CSwitch_V1",
                "payload_bytes": 28, "interpreted_bytes": 20,
                "per_tx": per, "parent_out_sample": po[:6], "parent_in_sample": pi[:6]},
               indent=1, ensure_ascii=False), encoding="utf-8")
print("wrote analysis/cswitch-final.json")

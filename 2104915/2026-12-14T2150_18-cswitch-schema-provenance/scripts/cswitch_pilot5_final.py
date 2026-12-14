#!/usr/bin/env python3
"""Final, terminology-correct per-TX CSwitch summary for PILOT5 ONLY.

Captures kept distinct:
  pilot5   parent 25436 / GM TID 30480 / profile etl/profile-pilot5.json /
           ETL etl/ffipc-pilot5.etl -> decoded etl/dp5/trace.csv
  r1       parent 25476 (different capture)
  GHA cold parent 8580 (different capture; profile-cold_live_1.json)

The TX windows here are built from etl/dp5-parsed/firefox_events.csv (pilot5, parent
25436 / content 11248), NOT from the GHA profile. Do not attribute these CSwitch
counts to GHA TX3/TX4/TX6.

Terminology:
  {3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c} = classic EVENT CLASS GUID (Thread/CSwitch),
  NOT a provider GUID. Classic NT Kernel Logger has no manifest Provider identity
  in tracerpt output (<Provider /> empty).

Authoritative schema (Microsoft CSwitch + PerfView CSwitchTraceData):
  TIDs: dword@0 = NewThreadId, dword@4 = OldThreadId
  byte@8 NewPrio, @9 OldPrio, @10 PreviousCState, @11 SpareByte,
  byte@12 OldThreadWaitReason, @13 OldThreadWaitMode, @14 OldThreadState,
  @15 IdealProcessor, dword@16 NewThreadWaitTime, dword@20 Reserved.
  Microsoft WaitReason enum (authoritative, use exact names):
   0 Executive, 1 FreePage, 2 PageIn, 3 PoolAllocation, 4 DelayExecution,
   5 Suspended, 6 UserRequest, 7 WrExecutive, 8 WrFreePage, 9 WrPageIn,
   10 WrPoolAllocation, 11 WrDelayExecution, 12 WrSuspended, 13 WrUserRequest,
   14 WrEventPair, 15 WrQueue, 16 WrLpcReceive, 17 WrLpcReply, 18 WrVirtualMemory,
   19 WrPageOut, 20 WrRendezvous, 21 WrKeyedEvent, 22 WrTerminated,
   23 WrProcessInSwap, 24 WrCpuRateControl, 25 WrCalloutStack, 26 WrKernel,
   27 WrResource, 28 WrPushLock, 29 WrMutex, 30 WrQuantumEnd, 31 WrDispatchInt,
   32 WrPreempted, 33 WrYieldExecution, 34 WrFastMutex, 35 WrGuardedMutex,
   36 WrRundown, 37 MaximumWaitReason.
WaitMode allowed only {0 KernelMode, 1 UserMode}; our byte13 values (44/100/101/...)
are OUT OF RANGE -> WaitMode decoding = NOT VERIFIED (layout deviation on this build).
"""
import csv
import datetime as dt
import json
import struct
from collections import Counter
from pathlib import Path

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
d = json.loads((WS / "analysis/cswitch-thread-provider.json").read_text(encoding="utf-8"))
WR = {0:"Executive",1:"FreePage",2:"PageIn",3:"PoolAllocation",4:"DelayExecution",
      5:"Suspended",6:"UserRequest",7:"WrExecutive",8:"WrFreePage",9:"WrPageIn",
      10:"WrPoolAllocation",11:"WrDelayExecution",12:"WrSuspended",13:"WrUserRequest",
      14:"WrEventPair",15:"WrQueue",16:"WrLpcReceive",17:"WrLpcReply",18:"WrVirtualMemory",
      19:"WrPageOut",20:"WrRendezvous",21:"WrKeyedEvent",22:"WrTerminated",
      23:"WrProcessInSwap",24:"WrCpuRateControl",25:"WrCalloutStack",26:"WrKernel",
      27:"WrResource",28:"WrPushLock",29:"WrMutex",30:"WrQuantumEnd",31:"WrDispatchInt",
      32:"WrPreempted",33:"WrYieldExecution",34:"WrFastMutex",35:"WrGuardedMutex",
      36:"WrRundown",37:"MaximumWaitReason"}
ST = {0:"Initialized",1:"Ready",2:"Running",3:"Standby",4:"Terminated",
      5:"Waiting",6:"Transition",7:"DeferredReady"}
PARENT_GM = 30480


def decode(r):
    b = bytes.fromhex(r["raw"])
    w13 = struct.unpack_from("<b", b, 13)[0]
    w12 = struct.unpack_from("<b", b, 12)[0]
    w14 = struct.unpack_from("<b", b, 14)[0]
    return {"time": r["time"],
            "new_tid": struct.unpack_from("<I", b, 0)[0],
            "old_tid": struct.unpack_from("<I", b, 4)[0],
            "new_prio": struct.unpack_from("<b", b, 8)[0],
            "old_prio": struct.unpack_from("<b", b, 9)[0],
            "previous_cstate_raw": struct.unpack_from("<B", b, 10)[0],
            "wait_reason_raw": w12, "wait_reason": WR.get(w12, f"raw{w12}"),
            "wait_mode_raw": w13,
            "wait_mode_valid": w13 in (0, 1),
            "old_state_raw": w14, "old_state": ST.get(w14, f"raw{w14}"),
            "new_wait_time": struct.unpack_from("<I", b, 16)[0]}


def P(x):
    return dt.datetime.fromisoformat(x)


all_ev = {}
for k in ("parent_gm_out", "parent_gm_in", "content_gm_out", "content_gm_in"):
    for r in d[k]:
        e = decode(r)
        all_ev[e["raw"] if "raw" in e else r["raw"]] = e
all_ev = list(all_ev.values())
po = [e for e in all_ev if e["old_tid"] == PARENT_GM]
pi = [e for e in all_ev if e["new_tid"] == PARENT_GM]
print("PILOT5 parent-GM (TID 30480): switched OUT", len(po), " switched IN", len(pi))
print("PILOT5 parent-GM OUT WaitReason (Microsoft names):",
      Counter(e["wait_reason"] for e in po).most_common())
print("PILOT5 parent-GM OUT OldThreadState:",
      Counter(e["old_state"] for e in po).most_common())
print("PILOT5 parent-GM OUT WaitMode byte13 valid(0/1)?",
      sum(1 for e in po if e["wait_mode_valid"]), "/", len(po))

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
    rec = {"tx": i, "capture": "pilot5", "window": [s.isoformat(), e.isoformat()],
           "parent_out": len(out), "parent_in": len(inn),
           "out_wait_reasons": dict(Counter(x["wait_reason"] for x in out)),
           "out_wait_reason_raws": dict(Counter(x["wait_reason_raw"] for x in out)),
           "out_states": dict(Counter(x["old_state"] for x in out)),
           "out_state_raws": dict(Counter(x["old_state_raw"] for x in out)),
           "wait_mode_valid_count": sum(1 for x in out if x["wait_mode_valid"])}
    per.append(rec)
    print(f"  pilot5 tx{i}: out={len(out)} in={len(inn)} reasons={rec['out_wait_reasons']} "
          f"states={rec['out_states']} valid_waitmode={rec['wait_mode_valid_count']}/{len(out)}")
(WS / "analysis" / "cswitch-pilot5-corrected.json").write_text(
    json.dumps({"capture": "pilot5", "parent_pid": 25436, "geckomain_tid": PARENT_GM,
                "event_class_guid": "{3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c}",
                "note": "NOT GHA cold (parent 8580); do not attribute to GHA TX3/TX4/TX6",
                "schema": "Microsoft CSwitch + PerfView CSwitchTraceData; byte13 out-of-range",
                "per_tx": per, "parent_out_total": len(po), "parent_in_total": len(pi),
                "parent_out_reasons": dict(Counter(e["wait_reason"] for e in po)),
                "parent_out_states": dict(Counter(e["old_state"] for e in po))},
               indent=1, ensure_ascii=False), encoding="utf-8")
print("wrote analysis/cswitch-pilot5-corrected.json")

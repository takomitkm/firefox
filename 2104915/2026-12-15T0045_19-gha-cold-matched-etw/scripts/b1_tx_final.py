#!/usr/bin/env python3
"""B1 matched-warm: FINAL per-transaction decomposition.

Correct transaction pairing (as session-09, parent-local markers):
  For each messageSeqno on the parent thread:
    T2 = transferEnd phase, direction=receiving  (parent I/O thread received)
    T4 = endpoint phase, side='parent', direction=receiving (dispatch-time proxy)
    T8 = endpoint phase, side='parent', direction=sending  (reply)
  dispatch = T4-T2; handler = T8-T4.
Filter to PContent::Msg_InitializeFamily / Reply_InitializeFamily only.

Then, using ETW header absolute SystemTime for parent-GM CSwitch, map profiler
relative ms -> ETW absolute via a constant offset determined by matching the
parent profiler wall range to the ETL's Firefox activity range (both same run).
We compute the offset from first/last parent-GM CSwitch bracketing the IPC activity;
because only *relative* windows matter for counts, we anchor via the known
meta.startTime (epoch ms) and ETW header ISO time at capture start.
"""
import datetime as dt
import json
import re
import struct
from collections import defaultdict
from pathlib import Path

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
THREAD = "{3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c}"
RX_SYS = re.compile(r"<System>(.*?)</System>", re.S)
RX_OP = re.compile(r"<Opcode>(\d+)</Opcode>")
RX_EVG = re.compile(r"<EventGuid>([^<]+)</EventGuid>")
RX_BIN = re.compile(r"<BinaryEventData>([^<]*)</BinaryEventData>")
RX_TM = re.compile(r'<TimeCreated[^>]*SystemTime="([^"]*)"')
RX_RI = re.compile(r"<RenderingInfo.*?<Opcode>([^<]+)</Opcode>", re.S)
RX_DATA = re.compile(r'<Data Name="([^"]*)"[^>]*>(.*?)</Data>', re.S)
WR = {0:"Executive",1:"FreePage",2:"PageIn",3:"PoolAllocation",4:"DelayExecution",
      5:"Suspended",6:"UserRequest",8:"WrFreePage",9:"WrPageIn",25:"WrCalloutStack",
      27:"WrResource",31:"WrDispatchInt",32:"WrPreempted",37:"MaximumWaitReason"}


def P(x):
    return dt.datetime.fromisoformat(x)


def markers(prof):
    th = prof["threads"][0]
    st = th["stringTable"]
    sch = th["markers"]["schema"]
    keys = list(sch.keys()) if isinstance(sch, dict) else sch
    for r in th["markers"]["data"]:
        rec = dict(zip(keys, r))
        nv = rec.get("name")
        name = st[nv] if isinstance(nv, int) and nv < len(st) else str(nv)
        yield name, rec


def txs(prof):
    byseq = defaultdict(lambda: {"t2": None, "t4": None, "t8": None, "type": ""})
    for name, rec in markers(prof):
        if name != "IPC":
            continue
        d = rec.get("data") or {}
        mt = str(d.get("messageType", ""))
        if "Msg_InitializeFamily" not in mt and "Reply_InitializeFamily" not in mt:
            continue
        seq = d.get("messageSeqno")
        t = rec.get("startTime", 0)
        e = byseq[seq]
        e["type"] = mt
        if d.get("phase") == "transferEnd" and d.get("direction") == "receiving":
            e["t2"] = t
        if (d.get("phase") == "endpoint" and d.get("side") == "parent"
                and d.get("direction") == "receiving"):
            e["t4"] = t
        if (d.get("phase") == "endpoint" and d.get("side") == "parent"
                and d.get("direction") == "sending"):
            e["t8"] = t
    out = []
    for seq, e in byseq.items():
        if e["t2"] is None or e["t4"] is None:
            continue
        out.append({"seq": seq, "t2": e["t2"], "t4": e["t4"], "t8": e["t8"],
                    "dispatch_ms": round(e["t4"] - e["t2"], 4),
                    "handler_ms": round(e["t8"] - e["t4"], 4) if e["t8"] else None,
                    "type": e["type"]})
    return sorted(out, key=lambda x: x["dispatch_ms"], reverse=True)


def main():
    out = {}
    for i in (1, 2, 3):
        tag = f"b1-warm-r{i}"
        prof = json.loads((WS / "etl" / f"profile-{tag}.json").read_text(encoding="utf-8"))
        ptid = prof["threads"][0]["tid"]
        tr = txs(prof)
        # parse ETW for parent-GM CSwitch + HardFault with font paths
        csw, hf = [], {}
        fr = {}
        with (WS / "etl" / f"{tag}-decoded" / "trace.xml").open("r", encoding="utf-8", errors="replace") as f:
            block = None
            for line in f:
                if block is None:
                    if line.lstrip().startswith("<Event"):
                        block = line
                    continue
                block += line
                if not line.lstrip().startswith("</Event>"):
                    continue
                sm = RX_SYS.search(block); sb = sm.group(1) if sm else ""
                om = RX_OP.search(sb); op = om.group(1) if om else ""
                eg = RX_EVG.search(block)
                bn = RX_BIN.search(block)
                tm = RX_TM.search(sb); time = tm.group(1) if tm else ""
                ri = RX_RI.search(block); rn = ri.group(1).strip() if ri else ""
                if op == "36" and eg and eg.group(1).lower() == THREAD and bn:
                    b = bytes.fromhex(bn.group(1))
                    nt, ot = struct.unpack_from("<II", b, 0)
                    if ot == ptid or nt == ptid:
                        csw.append({"t": time, "old": ot, "new": nt,
                                    "wr": struct.unpack_from("<b", b, 12)[0],
                                    "state": struct.unpack_from("<b", b, 14)[0],
                                    "wait": struct.unpack_from("<I", b, 16)[0]})
                elif rn == "FileRundown":
                    d = {m.group(1).strip(): m.group(2).strip() for m in RX_DATA.finditer(block)}
                    if d.get("FileObject") and d.get("FileName"):
                        fr[d["FileObject"]] = d["FileName"]
                elif "HardFault" in block:
                    d = {m.group(1).strip(): m.group(2).strip() for m in RX_DATA.finditer(block)}
                    v = d.get("TThreadId", "")
                    try:
                        v = str(int(v, 16)) if v.lower().startswith("0x") else v
                    except ValueError:
                        pass
                    if v == str(ptid) and d.get("FileObject"):
                        hf[time] = {"fo": d["FileObject"], "path": fr.get(d["FileObject"], "")}
                block = None
        csw.sort(key=lambda x: x["t"])
        # clock bridge: profiler meta.startTime (ms since 1601 epoch per Gecko) vs ETW FILETIME
        # Both are absolute; compute using first CSwitch time and profiler relative to meta.start
        # (we only report the anchor; cross-event comparisons stay within ETW or within profiler).
        out[tag] = {"ptid": ptid, "transactions": tr,
                    "csw_parent_count": len(csw), "csw_out": sum(1 for c in csw if c["old"] == ptid),
                    "csw_in": sum(1 for c in csw if c["new"] == ptid),
                    "prof_start": prof["meta"]["startTime"],
                    "first_csw": csw[0]["t"] if csw else None,
                    "last_csw": csw[-1]["t"] if csw else None,
                    "hf_files": hf}
        print(f"{tag}: txs={len(tr)} max_dispatch={tr[0]['dispatch_ms'] if tr else 0}ms "
              f"max_handler={max((x['handler_ms'] or 0 for x in tr), default=0)}ms "
              f"csw_out={out[tag]['csw_out']} csw_in={out[tag]['csw_in']} hf={len(hf)}")
    (WS / "reports" / "b1-matched-final.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote reports/b1-matched-final.json")


if __name__ == "__main__":
    main()

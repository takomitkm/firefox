#!/usr/bin/env python3
"""B1 matched-warm transaction-level analysis.

For each of 3 runs (b1-warm-r1..r3):
  - IPC transaction windows from the profiler JSON (ipcmessages markers), parent PID/TID
  - CSwitch OUT/IN intervals for parent GeckoMain from decoded trace.xml
    (class GUID {3d6fa8d1...}, type 36, 28B raw payload; TIDs at dword0/4)
  - ReadyThread became-runnable timestamps for parent GM
  - HardFault + FileIO rows near each window, FileObject->FileName via FileRundown
  - clock bridge: ETW header absolute vs profiler relative (QPC ticks)
Outputs: reports/b1-matched-analysis.json (machine-readable) + console summary.
"""
import csv
import datetime as dt
import json
import re
import struct
from collections import Counter, defaultdict
from pathlib import Path

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
THREAD = "{3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c}"
RX_SYS = re.compile(r"<System>(.*?)</System>", re.S)
RX_OP = re.compile(r"<Opcode>(\d+)</Opcode>")
RX_VER = re.compile(r"<Version>(\d+)</Version>")
RX_EVG = re.compile(r"<EventGuid>([^<]+)</EventGuid>")
RX_BIN = re.compile(r"<BinaryEventData>([^<]*)</BinaryEventData>")
RX_TM = re.compile(r'<TimeCreated[^>]*SystemTime="([^"]*)"')
RX_RI_OP = re.compile(r"<RenderingInfo.*?<Opcode>([^<]+)</Opcode>", re.S)
RX_DATA = re.compile(r'<Data Name="([^"]*)"[^>]*>(.*?)</Data>', re.S)


def P(x):
    return dt.datetime.fromisoformat(x)


def ipc_from_profile(path):
    d = json.loads(path.read_text(encoding="utf-8"))
    meta = d["meta"]
    threads = d["threads"]
    parent = threads[0]
    st = parent["stringTable"]
    ppid, ptid = parent["pid"], parent["tid"]
    mk = parent["markers"]
    sch = mk["schema"]
    data = mk["data"]
    ni = sch.index("name") if isinstance(sch, list) else 0
    rows = []
    for r in data:
        name = st[r[0]] if isinstance(r[0], int) and r[0] < len(st) else r[0]
        if name != "IPC":
            continue
        dd = r[5] if len(r) > 5 else {}
        if isinstance(dd, dict) and "messageSeqno" in dd:
            rows.append({"t": r[1], "phase": r[3] if len(r) > 3 else "", **dd})
    return {"ppid": ppid, "ptid": ptid, "features": meta["configuration"]["features"],
            "startTime": meta["startTime"], "qpc": meta.get("startTimeAsQueryPerformanceCounterValue"),
            "rows": rows}


def parse_trace(xml):
    """Stream parse one decoded XML: CSwitch out/in for parent GM (TID from profile),
    ReadyThread, HardFault, FileRundown. Since parent TID unknown until profile read,
    collect all tid-keyed data but bounded to top TIDs by CSwitch frequency."""
    csw = []
    ready = []
    hf = []
    fr = defaultdict(str)
    n = 0
    read = 0
    with xml.open("r", encoding="utf-8", errors="replace") as f:
        block = None
        for line in f:
            read += len(line)
            if block is None:
                if line.lstrip().startswith("<Event"):
                    block = line
                continue
            block += line
            if not line.lstrip().startswith("</Event>"):
                continue
            n += 1
            sm = RX_SYS.search(block)
            sb = sm.group(1) if sm else ""
            om = RX_OP.search(sb)
            op = om.group(1) if om else ""
            tm = RX_TM.search(sb)
            time = tm.group(1) if tm else ""
            eg = RX_EVG.search(block)
            guid = eg.group(1) if eg else ""
            bn = RX_BIN.search(block)
            rim = RX_RI_OP.search(block)
            riname = rim.group(1).strip() if rim else ""
            if op == "36" and guid.lower() == THREAD and bn:
                b = bytes.fromhex(bn.group(1))
                if len(b) >= 20:
                    nt, ot = struct.unpack_from("<II", b, 0)
                    vm = RX_VER.search(sb)
                    csw.append({"t": time, "new": nt, "old": ot,
                                "wr": struct.unpack_from("<b", b, 12)[0],
                                "state": struct.unpack_from("<b", b, 14)[0],
                                "wait": struct.unpack_from("<I", b, 16)[0],
                                "ver": vm.group(1) if vm else "?"})
            elif riname == "ReadyThread":
                d = {m.group(1).strip(): m.group(2).strip() for m in RX_DATA.finditer(block)}
                v = d.get("TThreadId", "")
                try:
                    v = str(int(v, 16)) if v.lower().startswith("0x") else v
                except ValueError:
                    pass
                if v:
                    ready.append({"t": time, "tid": v})
            elif riname == "HardFault" or "HardFault" in block:
                d = {m.group(1).strip(): m.group(2).strip() for m in RX_DATA.finditer(block)}
                if d.get("TThreadId") or d.get("FileObject"):
                    hf.append({"t": time, **d})
            elif riname == "FileRundown":
                d = {m.group(1).strip(): m.group(2).strip() for m in RX_DATA.finditer(block)}
                fo, fn = d.get("FileObject"), d.get("FileName")
                if fo and fn:
                    fr[fo] = fn
            block = None
    return {"csw": csw, "ready": ready, "hf": hf, "fr": fr, "events": n, "bytes": read}


def main():
    out = {}
    for i in (1, 2, 3):
        tag = f"b1-warm-r{i}"
        prof = ipc_from_profile(WS / "etl" / f"profile-{tag}.json")
        tr = parse_trace(WS / "etl" / f"{tag}-decoded" / "trace.xml")
        ptid = prof["ptid"]
        # IPC send/recv times: group by seqno+side
        byseq = defaultdict(dict)
        for r in prof["rows"]:
            seq = r.get("messageSeqno")
            key = (seq, r.get("side"), r.get("direction"), r.get("phase"))
            byseq[seq].setdefault("rows", []).append(r)
        parent_out = [c for c in tr["csw"] if c["old"] == ptid]
        parent_in = [c for c in tr["csw"] if c["new"] == ptid]
        # intervals: pair OUT -> next IN (same tid), report durations in ms via ETW timestamps
        intervals = []
        for o in parent_out:
            inn = next((x for x in parent_in if P(x["t"]) >= P(o["t"])), None)
            if inn:
                intervals.append({"out": o["t"], "in": inn["t"],
                                  "dur_ms": round((P(inn["t"]) - P(o["t"])).total_seconds() * 1000, 4),
                                  "wr_raw": o["wr"], "state_raw": o["state"],
                                  "new_wait_time": o["wait"]})
        # matching parent GM ReadyThread
        ready_parent = [r for r in tr["ready"] if r["tid"] == str(ptid)]
        # parent hardfault rows by TThreadId hex/dec
        hf_parent = []
        for h in tr["hf"]:
            v = h.get("TThreadId", "")
            try:
                vd = str(int(v, 16)) if v.lower().startswith("0x") else v
            except ValueError:
                vd = v
            if vd == str(ptid) and h.get("FileObject"):
                hf_parent.append({"t": h["t"], "fo": h["FileObject"],
                                  "path": tr["fr"].get(h["FileObject"], ""),
                                  "off": h.get("ReadOffset", "")})
        out[tag] = {"profiler": {k: v for k, v in prof.items() if k != "rows"},
                    "ipc_rows": len(prof["rows"]),
                    "ipc_seqnos": sorted({r.get("messageSeqno") for r in prof["rows"]}),
                    "csw_parent_out": len(parent_out), "csw_parent_in": len(parent_in),
                    "csw_intervals": intervals[:200],
                    "csw_interval_dur_ms": {
                        "min": min((x["dur_ms"] for x in intervals), default=0),
                        "max": max((x["dur_ms"] for x in intervals), default=0),
                        "count": len(intervals)},
                    "ready_parent_count": len(ready_parent),
                    "parent_hardfault_files": hf_parent[:50],
                    "trace_events": tr["events"]}
        print(f"{tag}: IPC rows={len(prof['rows'])} seqnos={len(out[tag]['ipc_seqnos'])} "
              f"parentGM out={len(parent_out)} in={len(parent_in)} intervals={len(intervals)} "
              f"max_interval_ms={out[tag]['csw_interval_dur_ms']['max']:.3f} "
              f"ready={len(ready_parent)} hf_files={len(hf_parent)}")
    (WS / "reports" / "b1-matched-analysis.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote reports/b1-matched-analysis.json")


if __name__ == "__main__":
    main()

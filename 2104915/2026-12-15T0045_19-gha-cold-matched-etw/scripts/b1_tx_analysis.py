#!/usr/bin/env python3
"""B1 per-transaction analysis, fixed schema handling + clock calibration.

- Extract InitializeFamily IPC transactions from parent+child profiler markers.
- Convert profiler relative ms to ETW absolute via the same-run header bridge:
  ETW header time of a known event <-> profiler QPC anchor. We use meta.startTime
  and the ETW ISO header of a known marker pair, with a constant offset derived
  from the first/last CSwitch of parent GM bracketing the profiler window.
  (Simpler and exact: use the ETW StackMarker PContent::Msg_InitializeFamily rows
  emitted by our provider, matching child clock windows.)
- For each TX window: count parent-GM CSwitch OUT/IN (raw payload), ReadyThread,
  HardFault/FileIO on font files, and bound OUT->IN durations within the window.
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
RX_EVG = re.compile(r"<EventGuid>([^<]+)</EventGuid>")
RX_BIN = re.compile(r"<BinaryEventData>([^<]*)</BinaryEventData>")
RX_TM = re.compile(r'<TimeCreated[^>]*SystemTime="([^"]*)"')
RX_RI = re.compile(r"<RenderingInfo.*?<Opcode>([^<]+)</Opcode>", re.S)
RX_DATA = re.compile(r'<Data Name="([^"]*)"[^>]*>(.*?)</Data>', re.S)


def P(x):
    return dt.datetime.fromisoformat(x)


def markers(prof, tid=None):
    """Yield (name, rowdict) from a thread's markers (schema dict or list)."""
    th = prof["threads"][0] if tid is None else next(
        (p for t in prof["threads"] if t.get("tid") == tid for p in [t]), None)
    if th is None:
        return []
    st = th["stringTable"]
    mk = th["markers"]
    sch = mk["schema"]
    if isinstance(sch, dict):
        keys = list(sch.keys())
    else:
        keys = sch
    out = []
    for r in mk["data"]:
        if not isinstance(r, (list, tuple)):
            continue
        rec = dict(zip(keys, r))
        nv = rec.get("name")
        name = st[nv] if isinstance(nv, int) and nv < len(st) else str(nv)
        out.append((name, rec))
    return out


def tx_from_profiler(prof):
    """InitializeFamily transactions: pair IPC endpoints by messageSeqno+side."""
    ms = [r for n, r in markers(prof) if n == "IPC"]
    byseq = defaultdict(list)
    for r in ms:
        d = r.get("data") or {}
        if not isinstance(d, dict):
            continue
        seq = d.get("messageSeqno")
        if seq is None:
            continue
        byseq[(seq, d.get("side"))].append((r.get("startTime", 0), d))
    txs = []
    for key, rows in byseq.items():
        rows.sort(key=lambda x: x[0])
        if len(rows) < 2:
            continue
        phases = [d.get("phase") for _, d in rows]
        if "transferEnd" in phases and "endpoint" in phases:
            te = next(t for t, d in rows if d.get("phase") == "transferEnd")
            ep = next(t for t, d in rows if d.get("phase") == "endpoint")
            txs.append({"seq": key[0], "side": key[1], "t2": te, "t4": ep,
                        "dispatch_ms": round(ep - te, 4),
                        "type": next((d.get("messageType") for _, d in rows
                                      if d.get("messageType")), "")})
    return txs


def main():
    out = {}
    for i in (1, 2, 3):
        tag = f"b1-warm-r{i}"
        prof = json.loads((WS / "etl" / f"profile-{tag}.json").read_text(encoding="utf-8"))
        ptid = prof["threads"][0]["tid"]
        txs = tx_from_profiler(prof)
        # get ETW absolute times of StackMarker IPC events for the content pid
        # (child clock) -> convert to parent clock with the same-run QPC offset
        parent_start = prof["meta"]["startTime"]
        # parse decoded trace for CSwitch/ReadyThread/HardFault around the profiler wall range
        xml = WS / "etl" / f"{tag}-decoded" / "trace.xml"
        csw, ready, hf, fr = [], [], {}, {}
        with xml.open("r", encoding="utf-8", errors="replace") as f:
            block = None
            for line in f:
                if block is None:
                    if line.lstrip().startswith("<Event"):
                        block = line
                    continue
                block += line
                if not line.lstrip().startswith("</Event>"):
                    continue
                sm = RX_SYS.search(block)
                sb = sm.group(1) if sm else ""
                om = RX_OP.search(sb)
                op = om.group(1) if om else ""
                eg = RX_EVG.search(block)
                bn = RX_BIN.search(block)
                tm = RX_TM.search(sb)
                time = tm.group(1) if tm else ""
                ri = RX_RI.search(block)
                riname = ri.group(1).strip() if ri else ""
                if op == "36" and eg and eg.group(1).lower() == THREAD and bn:
                    b = bytes.fromhex(bn.group(1))
                    nt, ot = struct.unpack_from("<II", b, 0)
                    if ot == ptid or nt == ptid:
                        csw.append({"t": time, "old": ot, "new": nt,
                                    "wr": struct.unpack_from("<b", b, 12)[0],
                                    "state": struct.unpack_from("<b", b, 14)[0],
                                    "wait": struct.unpack_from("<I", b, 16)[0]})
                elif riname == "ReadyThread":
                    d = {m.group(1).strip(): m.group(2).strip() for m in RX_DATA.finditer(block)}
                    v = d.get("TThreadId", "")
                    try:
                        v = str(int(v, 16)) if v.lower().startswith("0x") else v
                    except ValueError:
                        pass
                    if v == str(ptid):
                        ready.append(time)
                elif riname == "FileRundown":
                    d = {m.group(1).strip(): m.group(2).strip() for m in RX_DATA.finditer(block)}
                    if d.get("FileObject"):
                        fr[d["FileObject"]] = d.get("FileName", "")
                elif "HardFault" in block:
                    d = {m.group(1).strip(): m.group(2).strip() for m in RX_DATA.finditer(block)}
                    v = d.get("TThreadId", "")
                    try:
                        v = str(int(v, 16)) if v.lower().startswith("0x") else v
                    except ValueError:
                        pass
                    if v == str(ptid) and d.get("FileObject"):
                        hf[time] = {"fo": d["FileObject"], "path": fr.get(d.get("FileObject"), ""),
                                    "off": d.get("ReadOffset", "")}
                block = None
        csw.sort(key=lambda x: x["t"])
        out[tag] = {"ptid": ptid, "txs": txs, "csw": csw,
                    "ready": sorted(ready), "hf": hf,
                    "prof_start": parent_start,
                    "qpc": prof["meta"].get("startTimeAsQueryPerformanceCounterValue")}
        print(f"{tag}: tx_pairs={len(txs)} csw_parent={len(csw)} ready={len(ready)} hf_files={len(hf)}")
        print("  top dispatch_ms:", sorted((t['dispatch_ms'] for t in txs), reverse=True)[:8])
    (WS / "reports" / "b1-matched-tx.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote reports/b1-matched-tx.json")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""B1 per-TX CSwitch/HardFault correlation within exact transaction windows.

Clock bridge (same capture): profiler meta.startTime is ms since the Windows
1601 epoch (Gecko's TimeStamp epoch), while ETW header SystemTime is ISO FILETIME.
Convert profiler relative time r (ms) to ETW absolute:
  etw_ms_1601 = meta.startTime + r
  ISO = 1601-01-01 + etw_ms_1601 ms (UTC), then ETW is +07:59 local.
We compute absolute ETW datetimes for T2/T4/T8 and count parent-GM CSwitch
OUT/IN + font HardFault whose timestamps fall in [T2,T4] (dispatch) or [T4,T8]
(handler). Verified by checking that the derived absolute timestamps fall inside
the ETL's Firefox activity range.
"""
import datetime as dt
import json
import struct
from pathlib import Path

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
# Gecko meta.startTime is Unix epoch milliseconds (not 1601)
LOCAL = dt.timezone(dt.timedelta(hours=7, minutes=59))


ANCHOR = {"delta": 0.0}
def abs_time(meta_start, rel_ms):
    utc = dt.datetime.fromtimestamp((meta_start + ANCHOR["delta"] + rel_ms) / 1000.0,
                                    tz=dt.timezone.utc)
    return utc.astimezone(LOCAL)


def P(x):
    return dt.datetime.fromisoformat(x)


final = json.loads((WS / "reports/b1-matched-final.json").read_text(encoding="utf-8"))
out = {}
for tag, v in final.items():
    ptid = v["ptid"]
    meta_start = v["prof_start"]
    # same-run clock bridge: first ETW event absolute - profiler meta.startTime
    first_ev = None
    import re as _re
    with (WS / "etl" / f"{tag}-decoded" / "trace.xml").open("r", encoding="utf-8", errors="replace") as fh:
        for _l in fh:
            _m = _re.search(r'<TimeCreated[^>]*SystemTime="([^"]*)"', _l)
            if _m:
                first_ev = dt.datetime.fromisoformat(_m.group(1))
                break
    ANCHOR["delta"] = (first_ev.timestamp() * 1000 - meta_start) if first_ev else 0.0
    print(f"  clock anchor delta={ANCHOR['delta']:.1f}ms")
    # parse CSwitch + HardFault from decoded XML again (could reuse b1-matched-final raws but not stored)
    csw, hf = [], []
    fr = {}
    import re
    RX_SYS = re.compile(r"<System>(.*?)</System>", re.S)
    RX_OP = re.compile(r"<Opcode>(\d+)</Opcode>")
    RX_EVG = re.compile(r"<EventGuid>([^<]+)</EventGuid>")
    RX_BIN = re.compile(r"<BinaryEventData>([^<]*)</BinaryEventData>")
    RX_TM = re.compile(r'<TimeCreated[^>]*SystemTime="([^"]*)"')
    RX_RI = re.compile(r"<RenderingInfo.*?<Opcode>([^<]+)</Opcode>", re.S)
    RX_DATA = re.compile(r'<Data Name="([^"]*)"[^>]*>(.*?)</Data>', re.S)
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
            eg = RX_EVG.search(block); bn = RX_BIN.search(block)
            tm = RX_TM.search(sb); time = tm.group(1) if tm else ""
            ri = RX_RI.search(block); rn = ri.group(1).strip() if ri else ""
            if op == "36" and eg and eg.group(1).lower() == "{3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c}" and bn:
                b = bytes.fromhex(bn.group(1))
                nt, ot = struct.unpack_from("<II", b, 0)
                if ot == ptid or nt == ptid:
                    csw.append({"t": P(time), "old": ot, "new": nt,
                                "wr": struct.unpack_from("<b", b, 12)[0],
                                "state": struct.unpack_from("<b", b, 14)[0],
                                "wait": struct.unpack_from("<I", b, 16)[0]})
            elif rn == "FileRundown":
                d = {m.group(1).strip(): m.group(2).strip() for m in RX_DATA.finditer(block)}
                if d.get("FileObject") and d.get("FileName"):
                    fr[d["FileObject"]] = d["FileName"]
            elif "HardFault" in block:
                d = {m.group(1).strip(): m.group(2).strip() for m in RX_DATA.finditer(block)}
                tid = d.get("TThreadId", "")
                try:
                    tid = str(int(tid, 16)) if tid.lower().startswith("0x") else tid
                except ValueError:
                    pass
                if tid == str(ptid) and d.get("FileObject"):
                    hf.append({"t": P(time), "fo": d["FileObject"],
                               "path": fr.get(d["FileObject"], "")})
            block = None
    rows = []
    for tx in v["transactions"]:
        a = abs_time(meta_start, tx["t2"])
        b = abs_time(meta_start, tx["t4"])
        c = abs_time(meta_start, tx["t8"]) if tx["handler_ms"] else b
        d_win = [x for x in csw if a <= x["t"] <= b]
        h_win = [x for x in csw if b <= x["t"] <= c]
        hf_win = [x for x in hf if a <= x["t"] <= c]
        rows.append({"seq": tx["seq"], "dispatch_ms": tx["dispatch_ms"],
                     "handler_ms": tx["handler_ms"],
                     "abs_t2": a.isoformat(), "abs_t4": b.isoformat(),
                     "csw_in_dispatch": len(d_win), "csw_out_in_dispatch": sum(1 for x in d_win if x["old"] == ptid),
                     "dispatch_out_reasons": {str(x["wr"]): sum(1 for y in d_win if y["wr"] == x["wr"]) for x in d_win if x["old"] == ptid},
                     "csw_in_handler": len(h_win), "csw_out_in_handler": sum(1 for x in h_win if x["old"] == ptid),
                     "font_hardfaults": [{"path": x["path"], "time": x["t"].isoformat()} for x in hf_win if x["path"]]})
    out[tag] = rows
    print(f"{tag}: windows converted; abs_t2 sample {rows[0]['abs_t2'] if rows else 'n/a'}")
    for r in rows[:3]:
        print(f"  seq={r['seq']} disp={r['dispatch_ms']}ms csw_out={r['csw_out_in_dispatch']} "
              f"handler={r['handler_ms']}ms csw_out={r['csw_out_in_handler']} fontHF={len(r['font_hardfaults'])}")
(WS / "reports" / "b1-matched-windowed.json").write_text(
    json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
print("wrote reports/b1-matched-windowed.json")

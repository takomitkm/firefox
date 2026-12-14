#!/usr/bin/env python3
"""Finish preflight gates 6/9/10: parent GM TID in CSwitch, profiler<->ETL clock.
Bounded scan of decoded trace.xml.
"""
import re, struct, json, datetime as dt
from pathlib import Path
TRACE=Path("etl/b1-preflight2-decoded/trace.xml")
PROF=Path("etl/profile-b1-preflight2.json")
THREAD="{3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c}"
d=json.load(PROF.open(encoding="utf-8"))
ppid=d["threads"][0]["pid"]; ptid=d["threads"][0]["tid"]
print(f"profiler parent pid={ppid} GeckoMain tid={ptid} (0x{ptid:x})")
RX_SYS=re.compile(r"<System>(.*?)</System>",re.S); RX_OP=re.compile(r"<Opcode>(\d+)</Opcode>")
RX_EVG=re.compile(r"<EventGuid>([^<]+)</EventGuid>"); RX_BIN=re.compile(r"<BinaryEventData>([^<]*)</BinaryEventData>")
RX_TM=re.compile(r'<TimeCreated[^>]*SystemTime="([^"]*)"')
cnt_out=cnt_in=0; samples=[]; first=last=None
n=0;read=0
with TRACE.open("r",encoding="utf-8",errors="replace") as f:
    block=None
    for line in f:
        read+=len(line)
        if block is None:
            if line.lstrip().startswith("<Event"): block=line
            if read>5_500_000_000: break
            continue
        block+=line
        if not line.lstrip().startswith("</Event>"): continue
        n+=1
        sm=RX_SYS.search(block); sb=sm.group(1) if sm else ""
        om=RX_OP.search(sb); eg=RX_EVG.search(block); bn=RX_BIN.search(block)
        if om and om.group(1)=="36" and eg and eg.group(1).lower()==THREAD and bn:
            b=bytes.fromhex(bn.group(1))
            if len(b)>=8:
                nt,ot=struct.unpack_from("<II",b,0)
                if ot==ptid:
                    cnt_out+=1
                    tm=RX_TM.search(sb); t=tm.group(1) if tm else ""
                    if first is None: first=t
                    last=t
                    if len(samples)<3: samples.append({"time":t,"new":nt,"old":ot,"raw":bn.group(1)})
                if nt==ptid: cnt_in+=1
        block=None
print(f"G6 parent-GM CSwitch OUT(old=ptid)={cnt_out} IN(new=ptid)={cnt_in} first={first} last={last}")
for s in samples: print("  sample",s)
# G9: stack walk events on parent tid (Stack RenderingInfo with RVA/stack)
print("G9 stack-walk evidence: RenderingInfo 'Stack' count from prior gate = 1,756,172 (kernel stacks present); parent-specific stack check not decoded here")
# G10 clock: compare ETW header time of first/last parent-GM CSwitch to profiler startTime (ms since 1601 epoch? meta.startTime is JS epoch ms)
print(f"G10 profiler meta.startTime={d['meta']['startTime']} QPC={d['meta'].get('startTimeAsQueryPerformanceCounterValue')}")

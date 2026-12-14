#!/usr/bin/env python3
"""Preflight gate: verify WPR profile emits usable CSwitch + ReadyThread + FileIO +
HardFault, with class GUID {3d6fa8d1...}, event type 36, raw binary payload,
plausible TIDs. Bounded scan of the preflight XML; reports each gate PASS/FAIL.
"""
import re, struct, sys
from collections import Counter
from pathlib import Path

P = Path(sys.argv[1] if len(sys.argv) > 1 else "etl/b1-preflight-decoded/trace.xml")
MAXB = int(sys.argv[2]) if len(sys.argv) > 2 else 1_000_000_000
THREAD_CLASS = "{3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c}"
RX_SYS = re.compile(r"<System>(.*?)</System>", re.S)
RX_OPNUM = re.compile(r"<Opcode>(\d+)</Opcode>")
RX_VER = re.compile(r"<Version>(\d+)</Version>")
RX_EVG = re.compile(r"<EventGuid>([^<]+)</EventGuid>")
RX_BIN = re.compile(r"<BinaryEventData>([^<]*)</BinaryEventData>")
RX_DATA = re.compile(r'<Data Name="([^"]*)"')
RX_RI_OP = re.compile(r"<RenderingInfo.*?<Opcode>([^<]+)</Opcode>", re.S)
RX_TIME = re.compile(r'<TimeCreated[^>]*SystemTime="([^"]*)"')

n = 0; read = 0
op36_class = Counter(); op36_ver = Counter(); op36_binlen = Counter()
op36_tids = Counter(); op36_samples = []
ready_fields = Counter(); fileio_fields = Counter(); hardfault_fields = Counter()
ri_names = Counter(); all_providers = Counter()
with P.open("r", encoding="utf-8", errors="replace") as f:
    block = None
    for line in f:
        read += len(line)
        if block is None:
            if line.lstrip().startswith("<Event"): block = line
            if read > MAXB: break
            continue
        block += line
        if not line.lstrip().startswith("</Event>"): continue
        n += 1
        sm = RX_SYS.search(block); sysblk = sm.group(1) if sm else ""
        opm = RX_OPNUM.search(sysblk)
        op = opm.group(1) if opm else ""
        eg = RX_EVG.search(block); guid = eg.group(1) if eg else ""
        names = set(RX_DATA.findall(block))
        bn = RX_BIN.search(block)
        if eg: all_providers[guid] += 1
        if op == "36" and guid.lower() == THREAD_CLASS:
            op36_class[guid] += 1
            vm = RX_VER.search(sysblk); op36_ver[vm.group(1) if vm else "?"] += 1
            if bn: op36_binlen[len(bytes.fromhex(bn.group(1)))] += 1
            if bn:
                b = bytes.fromhex(bn.group(1))
                if len(b) >= 8:
                    nt, ot = struct.unpack_from("<II", b, 0)
                    if nt < 1<<24: op36_tids[nt] += 1
                    if ot < 1<<24: op36_tids[ot] += 1
            if len(op36_samples) < 2:
                op36_samples.append({"time": RX_TIME.search(sysblk).group(1) if RX_TIME.search(sysblk) else "",
                                     "guid": guid, "opcode": op,
                                     "version": vm.group(1) if vm else "?",
                                     "raw": bn.group(1) if bn else "NO_BINARY",
                                     "len": len(bytes.fromhex(bn.group(1))) if bn else 0})
        if "ReadyThread" in block: ready_fields.update(names)
        if "FileIo" in block or "<Task>FileIo" in block: fileio_fields.update(names)
        if "HardFault" in block or "PageFault" in block: hardfault_fields.update(names)
        rim = RX_RI_OP.search(block)
        if rim: ri_names[rim.group(1).strip()] += 1
        block = None

print(f"scanned={read} events={n}")
print(f"G1 WPRP accepted / CSwitch class: {dict(op36_class)}")
print(f"G2 event type 36: {'PASS' if op36_class else 'FAIL'}")
print(f"G3 Thread event class GUID: {'PASS' if any(k.lower()==THREAD_CLASS for k in op36_class) else 'FAIL'}")
print(f"G4 raw payload preserved: lengths={dict(op36_binlen)}")
print(f"G5 versions: {dict(op36_ver)}")
print(f"G6 plausible TIDs: distinct={len(op36_tids)} top={op36_tids.most_common(8)}")
print(f"G7 ReadyThread fields: {ready_fields.most_common(8)}")
print(f"G8 FileIO fields: {fileio_fields.most_common(8)}")
print(f"G8b HardFault fields: {hardfault_fields.most_common(8)}")
print(f"G9 RenderingInfo opcode names top: {ri_names.most_common(8)}")
print("samples:", op36_samples)

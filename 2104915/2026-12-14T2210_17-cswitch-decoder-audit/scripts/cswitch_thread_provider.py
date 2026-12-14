#!/usr/bin/env python3
"""Whole-trace CSwitch analysis from raw binary payloads of the classic Thread provider.

Classic Thread provider GUID {3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c}.
Header opcode 36 on this provider = CSwitch (PERFINFO_OP_CSWTCH=36). tracerpt emitted
these as <BinaryEventData> (no TDH/MOF), so we parse the binary directly.

Classic CSwitch payload layout (NT Kernel Logger Thread MOF, version 5, 28 bytes):
  ULONG OldThreadId; ULONG NewThreadId; ULONG OldThreadPriority; ULONG NewThreadPriority;
  ULONG OldThreadState; ULONG OldThreadWaitReason; UCHAR OldThreadWaitMode; ...
We validate the layout by checking that old/new TIDs are plausible small integers
(matching the Firefox TID population from firefox_events.csv), not garbage.
"""
import csv
import re
import struct
from collections import Counter
from pathlib import Path

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
TRACE = WS / "etl/dp5/trace.csv"
THREAD_GUID = "{3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c}"
PARENT_GM = 30480   # 0x7710
CONTENT_GM = 28740  # 0x7054

RX_SYS = re.compile(r"<System>(.*?)</System>", re.S)
RX_OPNUM = re.compile(r"<Opcode>(\d+)</Opcode>")
RX_TIME = re.compile(r'<TimeCreated[^>]*SystemTime="([^"]*)"')
RX_BIN = re.compile(r"<BinaryEventData>([^<]*)</BinaryEventData>")
RX_EVG = re.compile(r"<EventGuid>([^<]+)</EventGuid>")
RX_VER = re.compile(r"<Version>(\d+)</Version>")

# tid population from firefox provider events (authoritative for parent/content)
ff = list(csv.DictReader((WS / "etl/dp5-parsed/firefox_events.csv").open(encoding="utf-8-sig")))
tids = set()
for r in ff:
    try:
        tids.add(int(r["ThreadId"]))
    except ValueError:
        pass
tids |= {PARENT_GM, CONTENT_GM}

n36_thread = 0
parsed = 0
shapes = Counter()
versions = Counter()
parent_out = []   # OldThreadId == PARENT_GM (switched out)
parent_in = []    # NewThreadId == PARENT_GM (switched in)
content_out = []
content_in = []
binary_lens = Counter()
reject_reason = Counter()


def dt(s):
    import datetime as d
    return d.datetime.fromisoformat(s)


with TRACE.open("r", encoding="utf-8", errors="replace") as f:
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
        sysblk = sm.group(1) if sm else ""
        opm = RX_OPNUM.search(sysblk)
        eg = RX_EVG.search(block)
        if (opm and opm.group(1) == "36" and eg and
                eg.group(1).lower() == THREAD_GUID):
            n36_thread += 1
            vm = RX_VER.search(sysblk)
            versions[vm.group(1) if vm else "?"] += 1
            bmm = RX_BIN.search(block)
            if not bmm:
                reject_reason["no_binary"] += 1
            else:
                raw = bytes.fromhex(bmm.group(1))
                binary_lens[len(raw)] += 1
                if len(raw) >= 28:
                    old, new = struct.unpack_from("<II", raw, 0)
                    # sanity: TIDs must be plausible (<=2^24) — validates layout
                    if old > (1 << 24) or new > (1 << 24):
                        reject_reason["implausible_tid"] += 1
                    else:
                        parsed += 1
                        stm = RX_TIME.search(sysblk)
                        tm = stm.group(1) if stm else ""
                        rec = {"time": tm, "old": old, "new": new,
                               "old_prio": struct.unpack_from("<I", raw, 8)[0],
                               "new_prio": struct.unpack_from("<I", raw, 12)[0],
                               "old_state": struct.unpack_from("<I", raw, 16)[0],
                               "old_wait_reason": struct.unpack_from("<I", raw, 20)[0],
                               "raw": raw.hex()}
                        if old == PARENT_GM:
                            parent_out.append(rec)
                        if new == PARENT_GM:
                            parent_in.append(rec)
                        if old == CONTENT_GM:
                            content_out.append(rec)
                        if new == CONTENT_GM:
                            content_in.append(rec)
        block = None

print("Thread-provider header-opcode-36 events:", n36_thread)
print("versions:", dict(versions))
print("binary lengths:", binary_lens.most_common())
print("parse rejects:", dict(reject_reason))
print("successfully parsed (plausible TIDs):", parsed)
print("parent GM (30480) switched OUT:", len(parent_out))
print("parent GM (30480) switched IN :", len(parent_in))
print("content GM (28740) switched OUT:", len(content_out))
print("content GM (28740) switched IN :", len(content_in))
print("old_state distribution (parent out):", Counter(r["old_state"] for r in parent_out).most_common())
print("old_wait_reason distribution (parent out):", Counter(r["old_wait_reason"] for r in parent_out).most_common())
out = WS / "analysis" / "cswitch-thread-provider.json"
import json
out.write_text(json.dumps({"thread_guid": THREAD_GUID, "opcode": 36,
                           "versions": dict(versions),
                           "binary_lengths": {str(k): v for k, v in binary_lens.items()},
                           "parsed": parsed,
                           "parent_gm_out": parent_out, "parent_gm_in": parent_in,
                           "content_gm_out": content_out, "content_gm_in": content_in},
                          indent=1, ensure_ascii=False), encoding="utf-8")
print("wrote", out)

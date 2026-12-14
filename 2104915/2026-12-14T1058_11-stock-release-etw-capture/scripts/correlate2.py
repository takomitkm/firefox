#!/usr/bin/env python3
"""Correlate HardFault (mapped font I/O) and ReadyThread with IPC windows.
Uses TTID payload; parent GeckoMain=30480, content GeckoMain=28740.
"""
import csv
import datetime as dt
from collections import Counter

PARENT_TID = 30480
CONTENT_TID = 28740


def pt(x):
    return dt.datetime.fromisoformat(x)


def main() -> None:
    ff = list(csv.DictReader(open("firefox_events.csv", encoding="utf-8-sig")))
    ipf = [r for r in ff if r.get("MarkerName") == "PContent::Msg_InitializeFamily"]
    starts = sorted((r for r in ipf if r["Phase"] == "2"), key=lambda r: r["SystemTime"])
    ends = sorted((r for r in ipf if r["Phase"] == "3"), key=lambda r: r["SystemTime"])
    wins = [(pt(a["SystemTime"]), pt(b["SystemTime"]), i + 1) for i, (a, b) in enumerate(zip(starts, ends))]
    kr = list(csv.DictReader(open("kernel_events2.csv", encoding="utf-8-sig")))
    print(f"transaction windows (content clock) + parent/content-thread kernel activity:")
    for s, e, i in wins:
        hf_p = [r for r in kr if r["Name"] == "HardFault" and r["ThreadId"] == str(PARENT_TID) and s <= pt(r["SystemTime"]) <= e]
        hf_c = [r for r in kr if r["Name"] == "HardFault" and r["ThreadId"] == str(CONTENT_TID) and s <= pt(r["SystemTime"]) <= e]
        rt_p = [r for r in kr if r["Name"] == "ReadyThread" and r["ThreadId"] == str(PARENT_TID) and s <= pt(r["SystemTime"]) <= e]
        rt_c = [r for r in kr if r["Name"] == "ReadyThread" and r["ThreadId"] == str(CONTENT_TID) and s <= pt(r["SystemTime"]) <= e]
        print(f"\n  tx{i} ({(e-s).total_seconds()*1000:.3f}ms): HardFault parent={len(hf_p)} content={len(hf_c)} | ReadyThread parent={len(rt_p)} content={len(rt_c)}")
        for r in hf_p[:8]:
            print("    PF parent:", r["SystemTime"][11:23], {k: v for k, v in r.items() if v and k not in ("SystemTime", "ThreadId", "Name", "ProcessId")})
        for r in hf_c[:4]:
            print("    PF content:", r["SystemTime"][11:23], {k: v for k, v in r.items() if v and k not in ("SystemTime", "ThreadId", "Name", "ProcessId")})
    # Whole-capture hard faults on parent thread, for context
    allp = [r for r in kr if r["Name"] == "HardFault" and r["ThreadId"] == str(PARENT_TID)]
    print(f"\nparent GeckoMain hard faults whole capture: {len(allp)}")
    b = wins[0][0] - dt.timedelta(milliseconds=100)
    e2 = wins[-1][1] + dt.timedelta(milliseconds=100)
    near = [r for r in allp if b <= pt(r["SystemTime"]) <= e2]
    print(f"parent GeckoMain hard faults within +/-100ms of tx block: {len(near)}")


if __name__ == "__main__":
    main()
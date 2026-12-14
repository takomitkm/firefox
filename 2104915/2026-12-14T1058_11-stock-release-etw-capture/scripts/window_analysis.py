#!/usr/bin/env python3
"""Per-transaction window analysis: map kernel thread IDs to PIDs via Firefox
event Execution ProcessID, then list font file opens/reads and parent-thread
context switches inside each IPC transaction window."""
import csv
import datetime as dt
from collections import Counter, defaultdict

CONTENT = "11248"
PARENT = "25436"


def pt(x):
    return dt.datetime.fromisoformat(x)


def load(name):
    return list(csv.DictReader(open(name, encoding="utf-8-sig")))


def main() -> None:
    ff = load("firefox_events.csv")
    kr = load("kernel_events.csv")

    # thread -> pid map from Firefox events (Execution ProcessID + ThreadID)
    tmap = {}
    for r in ff:
        tmap[int(r["ThreadId"])] = int(r["ProcessId"])
    # augment: TTID fields in kernel rows sometimes carry it
    print(f"thread->pid map size {len(tmap)}; content threads: "
          f"{sorted(t for t,p in tmap.items() if p==int(CONTENT))[:10]}")
    print(f"parent threads: {sorted(t for t,p in tmap.items() if p==int(PARENT))[:15]}")

    ipf = [r for r in ff if r.get("MarkerName") == "PContent::Msg_InitializeFamily"]
    starts = sorted((r for r in ipf if r["Phase"] == "2"), key=lambda r: r["SystemTime"])
    ends = sorted((r for r in ipf if r["Phase"] == "3"), key=lambda r: r["SystemTime"])
    wins = [(pt(a["SystemTime"]), pt(b["SystemTime"]), i + 1)
            for i, (a, b) in enumerate(zip(starts, ends))]

    def isfont(p):
        pl = (p or "").lower().replace("\\", "/")
        return ("/fonts/" in pl or pl.endswith((".ttf", ".ttc", ".otf", ".woff", ".woff2"))
                or "fontcache" in pl or "dwrite" in pl)

    print("\n=== per-transaction windows (content GeckoMain thread 28740) ===")
    for s, e, i in wins:
        rows = [r for r in kr if s <= pt(r["SystemTime"]) <= e]
        font = [r for r in rows if isfont(r.get("OpenPath"))]
        reads = [r for r in rows if r["Name"] == "Read"]
        closes = [r for r in rows if r["Name"] == "Close"]
        # attribute threads
        att = Counter()
        for r in font:
            tid = int(r["ThreadId"])
            att[tmap.get(tid, f"tid{tid}")] += 1
        rd_att = Counter()
        for r in reads:
            tid = int(r["ThreadId"])
            rd_att[tmap.get(tid, f"tid{tid}")] += 1
        print(f"\ntx{i} {(e-s).total_seconds()*1000:.3f} ms  [{s.time()} .. {e.time()}]")
        print(f"  kernel rows in window={len(rows)}  fontOpens={len(font)}  reads={len(reads)}  closes={len(closes)}")
        print(f"  fontOpen by pid={dict(att)}")
        print(f"  reads by pid={dict(rd_att)}")
        for r in font[:8]:
            tid = int(r["ThreadId"])
            print(f"    {r['SystemTime'][11:23]} pid={tmap.get(tid,'?')} tid={tid} {r['Name']} {r['OpenPath']}")
        # parent-thread CSwitch inside window
        pcs = [r for r in kr if r["Name"] in ("CSwitch", "ReadyThread")
               and tmap.get(int(r["ThreadId"])) == int(PARENT)
               and s <= pt(r["SystemTime"]) <= e]
        print(f"  parent-thread CSwitch/ReadyThread in window: {len(pcs)}")

    # Immediate neighbourhood: font opens 200 ms around the whole transaction block
    t0 = wins[0][0] - dt.timedelta(milliseconds=300)
    t1 = wins[-1][1] + dt.timedelta(milliseconds=300)
    near = [r for r in kr if isfont(r.get("OpenPath")) and t0 <= pt(r["SystemTime"]) <= t1]
    print(f"\n=== font opens within +/-300 ms of transaction block: {len(near)} ===")
    for r in near[:40]:
        tid = int(r["ThreadId"])
        print(f"  {r['SystemTime'][11:23]} pid={tmap.get(tid,'?'):>6} tid={tid:>6} {r['Name']:6s} {r['OpenPath'][:100]}")


if __name__ == "__main__":
    main()
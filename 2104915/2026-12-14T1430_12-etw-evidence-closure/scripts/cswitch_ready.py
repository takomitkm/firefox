#!/usr/bin/env python3
"""Section 4: CSwitch / ReadyThread per-TX parent-GeckoMain analysis.

Uses cswitch.csv (real fields: OldThreadId/NewThreadId/OldThreadState/
OldThreadWaitReason/OldThreadWaitMode/...) and ready.csv, plus the thread
lifetime map, attributed to the parent GeckoMain TID (30480) / content 28740.

If cswitch.csv is empty (zero CSwitch captured), it reports NOT RUN and does
NOT infer wait reasons from ReadyThread alone (per the brief).
"""
import csv
import datetime as dt
from collections import Counter
from pathlib import Path

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
KD = WS / "etl/dp5-kernel3"
PARENT = "25436"
CONTENT = "11248"
PARENT_GM = "30480"
CONTENT_GM = "28740"
WAITREASON = {0: "Executive", 1: "Alertable", 2: "UserRequest", 3: "EventPair",
              4: "Mutant", 5: "MemoryNotAvailable", 6: "Queue", 7: "LpcReceive",
              8: "LpcReply", 9: "VirtualMemory", 10: "PageIn", 11: "PageOut",
              12: "Kernel", 13: "DelayExecution", 14: "Suspended",
              15: "KernelRequest", 16: "PowerEvent", 17: "PortalWait",
              18: "LowMemory"}


def pt(x):
    return dt.datetime.fromisoformat(x)


def dec_tid(v):
    v = (v or "").replace("0x", "").strip()
    try:
        return str(int(v, 16))
    except ValueError:
        return v


def load(p):
    return list(csv.DictReader(p.open(encoding="utf-8-sig"))) if p.is_file() else []


def main() -> None:
    ff = load(WS / "etl/dp5-parsed/firefox_events.csv")
    ipf = [r for r in ff if r.get("MarkerName") == "PContent::Msg_InitializeFamily"
           and r["ProcessId"] == CONTENT]
    starts = sorted((r for r in ipf if r["Phase"] == "2"), key=lambda r: r["SystemTime"])
    ends = sorted((r for r in ipf if r["Phase"] == "3"), key=lambda r: r["SystemTime"])
    wins = [(pt(a["SystemTime"]), pt(b["SystemTime"]), i)
            for i, (a, b) in enumerate(zip(starts, ends), 1)]

    cs = load(KD / "cswitch.csv")
    rdy = load(KD / "ready.csv")
    print(f"CSwitch events captured: {len(cs)}")
    print(f"ReadyThread events captured: {len(rdy)}")

    # ---- CSwitch real-field analysis for parent GeckoMain ----
    if cs:
        # A CSwitch where parent GM is the OLD thread = being switched OUT.
        out_ev = [r for r in cs if dec_tid(r.get("OldThreadId")) == PARENT_GM]
        in_ev = [r for r in cs if dec_tid(r.get("NewThreadId")) == PARENT_GM]
        print(f"parent-GM switched-OUT events: {len(out_ev)}; switched-IN: {len(in_ev)}")
        wr = Counter()
        for r in out_ev:
            reason = r.get("OldThreadWaitReason", "")
            try:
                rn = int(reason)
                wr[WAITREASON.get(rn, f"code{rn}")] += 1
            except ValueError:
                wr[reason or "(none)"] += 1
        print("  parent-GM wait-reason histogram (whole capture):", wr.most_common(12))
        # per-TX
        for w_s, w_e, i in wins:
            oe = [r for r in out_ev if w_s <= pt(r["SystemTime"]) <= w_e]
            ie = [r for r in in_ev if w_s <= pt(r["SystemTime"]) <= w_e]
            reasons = Counter()
            for r in oe:
                try:
                    reasons[WAITREASON.get(int(r.get("OldThreadWaitReason", "")), "?")] += 1
                except ValueError:
                    pass
            print(f"  tx{i}: out={len(oe)} in={len(ie)} reasons={dict(reasons)}")
        # Write per-TX summary CSV
        with (WS / "reports" / "cswitch-readythread-per-tx.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["tx", "window_start", "window_end", "parentGM_out",
                        "parentGM_in", "parentGM_waitreasons", "ready_parent", "ready_content"])
            for w_s, w_e, i in wins:
                oe = [r for r in cs if dec_tid(r.get("OldThreadId")) == PARENT_GM and w_s <= pt(r["SystemTime"]) <= w_e]
                ie = [r for r in cs if dec_tid(r.get("NewThreadId")) == PARENT_GM and w_s <= pt(r["SystemTime"]) <= w_e]
                reasons = ";".join(f"{WAITREASON.get(int(r.get('OldThreadWaitReason','-1')),'?')}"
                                   for r in oe)
                rp = sum(1 for r in rdy if dec_tid(r.get("TThreadId")) == PARENT_GM and w_s <= pt(r["SystemTime"]) <= w_e)
                rc = sum(1 for r in rdy if dec_tid(r.get("TThreadId")) == CONTENT_GM and w_s <= pt(r["SystemTime"]) <= w_e)
                w.writerow([i, w_s.isoformat(), w_e.isoformat(), len(oe), len(ie), reasons, rp, rc])
        print("wrote reports/cswitch-readythread-per-tx.csv")
        print("CSWITCH WAIT ATTRIBUTION: PARTIAL (real fields parsed)")
    else:
        # No CSwitch: report ReadyThread ONLY, and explicitly NOT RUN for wait reason.
        with (WS / "reports" / "cswitch-readythread-per-tx.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["tx", "window_start_ms", "window_end_ms", "ready_parent_GM",
                        "ready_content_GM", "note"])
            for w_s, w_e, i in wins:
                rp = sum(1 for r in rdy if dec_tid(r.get("TThreadId")) == PARENT_GM and w_s <= pt(r["SystemTime"]) <= w_e)
                rc = sum(1 for r in rdy if dec_tid(r.get("TThreadId")) == CONTENT_GM and w_s <= pt(r["SystemTime"]) <= w_e)
                w.writerow([i, w_s.isoformat(), w_e.isoformat(), rp, rc,
                            "NO CSwitch in trace; ReadyThread = became-runnable only, wait reason UNKNOWN"])
        print("wrote reports/cswitch-readythread-per-tx.csv (ReadyThread-only)")
        print("CSWITCH WAIT ATTRIBUTION: NOT RUN (zero CSwitch events in this capture; "
              "ReadyThread alone cannot establish a wait reason)")


if __name__ == "__main__":
    main()

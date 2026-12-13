#!/usr/bin/env python3
"""Decode all six InitializeFamily transactions from raw profile marker rows.

Content side: named markers 'PContent::Msg_InitializeFamily' (SplitStackMarker,
phase 2 = start, phase 3 = end) plus IPC markers (endpoint/transferStart/
transferEnd). Parent side: IPC markers for Msg_InitializeFamily and
Reply_InitializeFamily. Correlation via messageSeqno.
"""
import hashlib
import json
from pathlib import Path

PROFILE = Path(
    "S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/"
    "gha-results/49125630223/font-cold-live/profile-cold_live_1.json"
)
OUT = Path(
    "S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/"
    "validated-ipc-rows.json"
)
PARENT_PID = 8580
CONTENT_PID = 7960


def s_val(st, i):
    if isinstance(i, int) and 0 <= i < len(st):
        return st[i]
    return i


def iter_marks(thread):
    m = thread.get("markers")
    if not isinstance(m, dict) or not isinstance(m.get("data"), list):
        return
    schema = m.get("schema") or {}
    i_name = schema.get("name", 0)
    i_start = schema.get("startTime", 1)
    i_end = schema.get("endTime", 2)
    i_phase = schema.get("phase", 3)
    i_data = schema.get("data", 5)
    st = thread.get("stringTable") or []
    for ri, row in enumerate(m["data"]):
        if not isinstance(row, list) or i_name >= len(row):
            continue
        data = row[i_data] if i_data < len(row) else None
        yield {
            "row": ri,
            "name": s_val(st, row[i_name]),
            "startTime": row[i_start] if i_start < len(row) else None,
            "endTime": row[i_end] if i_end < len(row) else None,
            "phase": row[i_phase] if i_phase < len(row) else None,
            "data": data,
        }


def main() -> None:
    raw = PROFILE.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    d = json.loads(raw.decode("utf-8"))

    # Locate parent GeckoMain (top-level threads) and content GeckoMain pid 7960.
    parent_thread = None
    content_thread = None
    for t in d.get("threads") or []:
        if t.get("pid") == PARENT_PID and t.get("name") == "GeckoMain":
            parent_thread = t
    for p in d.get("processes") or []:
        for t in p.get("threads") or []:
            if t.get("pid") == CONTENT_PID and t.get("name") == "GeckoMain":
                content_thread = t
    if parent_thread is None or content_thread is None:
        raise SystemExit("threads not found")

    parent_rows = list(iter_marks(parent_thread))
    content_rows = list(iter_marks(content_thread))

    # Content named markers for InitializeFamily
    content_named = [r for r in content_rows
                     if r["name"] == "PContent::Msg_InitializeFamily"]
    # Content IPC rows for InitializeFamily (incl. Reply)
    content_ipc = [r for r in content_rows
                   if r["name"] == "IPC" and isinstance(r["data"], dict)
                   and "InitializeFamily" in str(r["data"].get("messageType"))]
    # Parent IPC rows for InitializeFamily (incl. Reply)
    parent_ipc = [r for r in parent_rows
                  if r["name"] == "IPC" and isinstance(r["data"], dict)
                  and "InitializeFamily" in str(r["data"].get("messageType"))]

    seqnos = sorted({r["data"]["messageSeqno"] for r in content_ipc})
    tx = {}
    for q in seqnos:
        cn = [r for r in content_named if True]  # named markers may not carry seqno
        cipc = [r for r in content_ipc if r["data"]["messageSeqno"] == q]
        pipc = [r for r in parent_ipc if r["data"]["messageSeqno"] == q]
        tx[str(q)] = {
            "seqno": q,
            "content_named": cn,
            "content_ipc": sorted(cipc, key=lambda r: r["startTime"]),
            "parent_ipc": sorted(pipc, key=lambda r: r["startTime"]),
        }

    result = {
        "profile": str(PROFILE),
        "sha256": sha,
        "parent_pid": PARENT_PID,
        "parent_tid": parent_thread.get("tid"),
        "content_pid": CONTENT_PID,
        "content_tid": content_thread.get("tid"),
        "meta_parent_startTime": d.get("meta", {}).get("startTime"),
        "seqnos": seqnos,
        "transactions": tx,
    }
    OUT.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("wrote", OUT)
    print("seqnos:", seqnos)
    print("parent meta.startTime:", result["meta_parent_startTime"])
    for q in seqnos:
        t = tx[str(q)]
        print(f"\n=== tx {q} (content named markers: {len(t['content_named'])}) ===")
        for r in t["content_named"]:
            print("  C-named", r["phase"], r["startTime"], r["endTime"], "row", r["row"])
        print("  content IPC:")
        for r in t["content_ipc"]:
            dd = r["data"]
            print(f"    t={r['startTime']:>10.4f} {dd['phase']:<14} {dd['direction']:<10} side={dd['side']:<7} sync={dd['sync']} row={r['row']} data={json.dumps(dd, ensure_ascii=False)[:220]}")
        print("  parent IPC:")
        for r in t["parent_ipc"]:
            dd = r["data"]
            print(f"    t={r['startTime']:>10.4f} {dd['phase']:<14} {dd['direction']:<10} side={dd['side']:<7} sync={dd['sync']} row={r['row']} data={json.dumps(dd, ensure_ascii=False)[:220]}")


if __name__ == "__main__":
    main()
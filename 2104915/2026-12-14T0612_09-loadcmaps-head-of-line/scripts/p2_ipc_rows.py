#!/usr/bin/env python3
"""Dump all IPC markers (name == 'IPC') from every thread, decoded.

Also dumps any marker whose data messageType contains InitializeFamily.
Writes analysis/ipc-markers-all.json and prints a compact table.
"""
import json
from pathlib import Path

PROFILE = Path(
    "S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/"
    "gha-results/49125630223/font-cold-live/profile-cold_live_1.json"
)
OUT = Path(
    "S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/"
    "ipc-markers-all.json"
)


def decode_thread(label, thread, includes):
    """Extract IPC marker rows from one thread."""
    m = thread.get("markers")
    if not isinstance(m, dict) or not isinstance(m.get("data"), list):
        return []
    schema = m.get("schema") or {}
    i_name = schema.get("name", 0)
    i_start = schema.get("startTime", 1)
    i_end = schema.get("endTime", 2)
    i_phase = schema.get("phase", 3)
    i_data = schema.get("data", 5)
    st = thread.get("stringTable") or []

    def s(i):
        if isinstance(i, int) and 0 <= i < len(st):
            return st[i]
        return i

    rows = []
    for ri, row in enumerate(m["data"]):
        if not isinstance(row, list) or i_name >= len(row):
            continue
        name = s(row[i_name])
        data = row[i_data] if i_data < len(row) else None
        mt = None
        if isinstance(data, dict):
            mt = data.get("messageType")
        if not (name == "IPC" or (isinstance(mt, str) and "InitializeFamily" in mt) or "InitializeFamily" in str(name)):
            continue
        rec = {
            "thread": label,
            "thread_name": thread.get("name"),
            "pid": thread.get("pid"),
            "tid": thread.get("tid"),
            "row": ri,
            "name": name,
            "startTime": row[i_start] if i_start < len(row) else None,
            "endTime": row[i_end] if i_end < len(row) else None,
            "phase": row[i_phase] if i_phase < len(row) else None,
            "data": data,
        }
        rows.append(rec)
    return rows


def main() -> None:
    d = json.loads(PROFILE.read_text(encoding="utf-8"))
    allrows = []
    for ti, t in enumerate(d.get("threads") or []):
        allrows += decode_thread(f"top{ti}:{t.get('name')}:{t.get('pid')}", t, None)
    for pi, p in enumerate(d.get("processes") or []):
        for ti, t in enumerate(p.get("threads") or []):
            allrows += decode_thread(f"proc{pi}/t{ti}:{t.get('name')}:{t.get('pid')}", t, None)

    OUT.write_text(json.dumps({"count": len(allrows), "rows": allrows}, indent=1), encoding="utf-8")
    print(f"wrote {OUT} with {len(allrows)} IPC-family rows")
    # Summary of message types found
    from collections import Counter
    c = Counter()
    for r in allrows:
        dta = r.get("data") or {}
        key = (r["thread_name"], r["pid"], r["name"],
               dta.get("messageType"), dta.get("phase"), dta.get("side"),
               dta.get("direction"))
        c[key] += 1
    for k, n in sorted(c.items(), key=lambda kv: (str(kv[0][1]), kv[0][3] or "", kv[0][4] or "")):
        print(n, "|", k)
    print("\n-- sample rows with InitializeFamily --")
    shown = 0
    for r in allrows:
        dta = r.get("data") or {}
        if "InitializeFamily" in str(dta.get("messageType")):
            print(json.dumps(r, ensure_ascii=False)[:500])
            shown += 1
            if shown > 20:
                break


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Read-only audit of the three B1 warm Gecko profiles' time metadata and marker schema."""
from pathlib import Path
import json
import pprint

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")

KEYS = [
    "startTime", "endTime", "profilingStartTime", "profilingEndTime",
    "startTimeAsQueryPerformanceCounterValue",
    "startTimeAsClockMonotonicNanosecondsSinceBoot",
    "processStartupTime", "shutdownTime", "profilingShutdownTime",
    "interval", "features", "product", "version", "buildID",
]

for name in ("b1-warm-r1", "b1-warm-r2", "b1-warm-r3"):
    path = WS / "etl" / f"profile-{name}.json"
    prof = json.loads(path.read_text(encoding="utf-8"))
    meta = prof.get("meta", {})
    print("=" * 80)
    print(name, "file_bytes", path.stat().st_size)
    print("meta type:", type(meta).__name__)
    if isinstance(meta, dict):
        for key in KEYS:
            if key in meta:
                print(f"meta.{key} = {meta[key]!r}")
        print("meta keys (all):", sorted(meta.keys()))
    print("threads:", len(prof.get("threads", [])))
    for i, th in enumerate(prof.get("threads", [])[:5]):
        print(f" thread[{i}] pid={th.get('pid')} tid={th.get('tid')} name={th.get('name')!r} "
              f"markers={len(th.get('markers', {}).get('data', []))} "
              f"stringTable={len(th.get('stringTable', []))}")
    th = prof.get("threads", [{}])[0]
    mk = th.get("markers", {})
    sch = mk.get("schema")
    print("marker schema type:", type(sch).__name__, "value:", pprint.pformat(sch, width=160))
    st = th.get("stringTable", [])
    print("stringTable first 25:", st[:25])
    rows = mk.get("data", [])
    print("marker data first 5 rows:")
    for row in rows[:5]:
        print(" ", repr(row)[:500])
    # IPC marker samples with schema expansion
    keys = list(sch.keys()) if isinstance(sch, dict) else list(sch or [])
    ipc = []
    for row in rows:
        if not isinstance(row, list):
            continue
        rec = dict(zip(keys, row))
        ni = rec.get("name")
        nm = st[ni] if isinstance(ni, int) and ni < len(st) else str(ni)
        if nm == "IPC":
            ipc.append(rec)
    print("IPC marker count:", len(ipc))
    for rec in ipc[:8]:
        print(" IPC row:", pprint.pformat(rec, width=200))

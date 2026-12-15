#!/usr/bin/env python3
"""Aggregate event-level ETW audit over all 7 ETLs using official ProcessTrace.

No XML, no huge JSONL. Tracks CSwitch (Thread class opcode 36 v5 28B) for the
parent/content GeckoMain TIDs, ReadyThread, provider event counts, timestamp
monotonicity, and writes compact JSON + CSV outputs.

usage: etw_event_audit.py <etl-dir> <out-dir> <tid-map.json>
"""
from __future__ import annotations
import argparse
import ctypes as C
import importlib.util
import json
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name):
    s = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m

er = load("etw_event_reader")
v2 = load("etw_header_reader_v2")

THREAD_CLASS = "{3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c}"
READY_CLASS = "{3d6fa8d0-fe05-11d0-9dda-00c04fd7ba7c}"
FILEIO_CLASS = "{90cbdc39-4a3e-11d1-84f4-0000f80464e3}"
PROCESS_CLASS = "{3d6fa8d0-fe05-11d0-9dda-00c04fd7ba7c}"


def audit_one(etl: Path, tids: set[int]) -> dict:
    hdr = v2.read_header(etl)
    scale = 10_000_000.0 / hdr["TRACE_LOGFILE_HEADER"]["PerfFreq"]
    csw = defaultdict(list)  # tid -> [(ts, old, new, wr, state, cpu)]
    ready = defaultdict(list)
    providers = Counter()
    n = 0
    ts_min = None
    ts_max = None
    regressions = 0
    wait_hist = Counter()
    state_hist = Counter()
    csw_bad = 0
    tt_hist = Counter()

    def cb(rp):
        nonlocal n, ts_min, ts_max, regressions, csw_bad
        r = rp.contents
        n += 1
        ts = r.EventHeader.TimeStamp
        if ts_min is None or ts < ts_min:
            ts_min = ts
        if ts_max is not None and ts < ts_max:
            regressions += 1  # per-buffer ordering caveat; report, do not assume corruption
        ts_max = ts if ts_max is None or ts > ts_max else ts_max
        pid = er.guid_str(r.EventHeader.ProviderId).lower()
        providers[pid] += 1
        op = r.EventHeader.EventDescriptor.Opcode
        if pid == THREAD_CLASS and op == 36 and r.UserDataLength >= 24:
            b = bytes(C.string_at(r.UserData, r.UserDataLength))
            try:
                nt, ot = struct.unpack_from("<II", b, 0)
                wr = struct.unpack_from("<b", b, 12)[0]
                st = struct.unpack_from("<b", b, 14)[0]
            except Exception:
                csw_bad += 1
                return
            for tid in (nt, ot):
                if tid in tids:
                    csw[tid].append((ts, ot, nt, wr, st,
                                     r.BufferContext.u.ProcessorIndex))
                    wait_hist[wr] += 1
                    state_hist[st] += 1
                    tt_hist[r.EventHeader.EventDescriptor.Task] += 1
        elif pid == READY_CLASS and r.UserDataLength >= 4:
            # ReadyThread payload: TThreadId is the first ULONG (classic MOF)
            try:
                wake = struct.unpack_from("<I", bytes(C.string_at(r.UserData, 4)), 0)[0]
            except Exception:
                return
            if wake in tids:
                ready[wake].append(ts)

    callback = er.CB(cb)
    lf = v2.EVENT_TRACE_LOGFILEW()
    lf.LogFileName = C.c_wchar_p(str(etl))
    lf.Mode.ProcessTraceMode = er.PROCESS_TRACE_MODE_EVENT_RECORD | er.PROCESS_TRACE_MODE_RAW_TIMESTAMP
    lf.Callbacks.EventRecordCallback = C.cast(callback, C.c_void_p)
    h = er.sechost.OpenTraceW(C.byref(lf))
    if h in (0, v2.INVALID_TRACEHANDLE):
        raise OSError(f"OpenTraceW failed: {etl}")
    try:
        er.sechost.ProcessTrace(C.byref(C.c_uint64(h)), 1, None, None)
    finally:
        er.sechost.CloseTrace(C.c_uint64(h))

    per_tid = {}
    pair_rows = []
    for tid, evs in csw.items():
        evs.sort(key=lambda x: x[0])
        outs = [e for e in evs if e[1] == tid]
        ins = [e for e in evs if e[2] == tid]
        ins_sorted = sorted(ins, key=lambda x: x[0])
        paired = []
        j = 0
        for o in outs:
            while j < len(ins_sorted) and ins_sorted[j][0] < o[0]:
                j += 1
            if j < len(ins_sorted):
                i = ins_sorted[j]
                dur = (i[0] - o[0]) * scale / 1000.0
                paired.append({"out_ts": o[0], "in_ts": i[0], "offcpu_ms": dur,
                               "out_cpu": o[5], "in_cpu": i[5],
                               "migration": o[5] != i[5], "wait_reason": o[3]})
                j += 1
        pair_rows.extend({"tid": tid, **p} for p in paired)
        per_tid[str(tid)] = {
            "csw_total": len(evs), "out": len(outs), "in": len(ins),
            "paired": len(paired),
            "offcpu_ms_median": round(sorted(p["offcpu_ms"] for p in paired)[len(paired)//2], 4) if paired else None,
            "offcpu_ms_max": round(max(p["offcpu_ms"] for p in paired), 4) if paired else None,
            "cpu_migrations": sum(1 for p in paired if p["migration"]),
            "ready_events": len(ready.get(tid, [])),
        }
    return {
        "etl": etl.name, "sha256_prefix": "", "total_events": n,
        "timestamp_first_qpc": ts_min, "timestamp_last_qpc": ts_max,
        "timestamp_backsteps": regressions,
        "csw_decode_failures": csw_bad,
        "provider_counts": dict(providers),
        "wait_reason_hist": {str(k): v for k, v in sorted(wait_hist.items())},
        "thread_state_hist": {str(k): v for k, v in sorted(state_hist.items())},
        "per_tid": per_tid,
        "paired_intervals": pair_rows,
        "notes": ["ReadyThread TThreadId read as first ULONG of classic payload; verify against XML for critical rows",
                  "timestamp_backsteps counts per-delivery regressions across CPU buffers; not proof of corruption"],
    }


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("etl_dir")
    ap.add_argument("out_dir")
    ap.add_argument("tid_map")
    a = ap.parse_args(argv[1:])
    tmap = json.loads(Path(a.tid_map).read_text(encoding="utf-8"))
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    results = []
    for p in sorted(Path(a.etl_dir).glob("*.etl")):
        tids = set(tmap.get(p.stem, []))
        res = audit_one(p, tids)
        results.append(res)
        (out / f"csw-pairs-{p.stem}.json").write_text(
            json.dumps({"per_tid": res["per_tid"], "paired_intervals": res["paired_intervals"]},
                       indent=1), encoding="utf-8")
        print(f"{p.name}: events={res['total_events']} tids={sorted(tids)} "
              f"paired={sum(v['paired'] for v in res['per_tid'].values())}", flush=True)
    slim = [{k: v for k, v in r.items() if k != "paired_intervals"} for r in results]
    (out / "etl-event-audit.json").write_text(json.dumps(slim, indent=2, ensure_ascii=False), encoding="utf-8")
    with (out / "thread-scheduling.csv").open("w", encoding="utf-8") as fh:
        fh.write("etl,tid,out,in,paired,offcpu_ms_median,offcpu_ms_max,cpu_migrations,ready_events\n")
        for r in results:
            for tid, v in r["per_tid"].items():
                fh.write(f"{r['etl']},{tid},{v['out']},{v['in']},{v['paired']},"
                         f"{v['offcpu_ms_median']},{v['offcpu_ms_max']},{v['cpu_migrations']},{v['ready_events']}\n")
    print("wrote etl-event-audit.json + thread-scheduling.csv")


if __name__ == "__main__":
    main(sys.argv)

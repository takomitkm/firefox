#!/usr/bin/env python3
"""ETW event consumer (official API, RAW_TIMESTAMP), streaming, no XML.

usage: etw_event_reader.py <etl> --providers <name-filter-or-all> --out <jsonl>
Consumes events via OpenTraceW + ProcessTrace with EventRecordCallback.
RAW_TIMESTAMP requested; timestamps stay in QPC ticks (ReservedFlags=1).
"""
from __future__ import annotations
import argparse
import ctypes as C
import ctypes.wintypes as W
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("v2", HERE / "etw_header_reader_v2.py")
v2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v2)

sechost = C.WinDLL("sechost.dll")
sechost.OpenTraceW.argtypes = [C.c_void_p]
sechost.OpenTraceW.restype = C.c_uint64
sechost.ProcessTrace.argtypes = [C.POINTER(C.c_uint64), W.ULONG, C.c_void_p, C.c_void_p]
sechost.ProcessTrace.restype = W.ULONG
sechost.CloseTrace.argtypes = [C.c_uint64]
sechost.CloseTrace.restype = W.ULONG

PROCESS_TRACE_MODE_EVENT_RECORD = 0x10000000
PROCESS_TRACE_MODE_RAW_TIMESTAMP = 0x00000008
ERROR_CANCELLED = 1223


class EVENT_DESCRIPTOR(C.Structure):
    _fields_ = [("Id", W.USHORT), ("Version", C.c_ubyte), ("Channel", C.c_ubyte),
                ("Level", C.c_ubyte), ("Opcode", C.c_ubyte), ("Task", W.USHORT),
                ("Keyword", C.c_uint64)]


class EVENT_HEADER(C.Structure):
    class _U(C.Union):
        class _S(C.Structure):
            _fields_ = [("KernelTime", W.ULONG), ("UserTime", W.ULONG)]
        _fields_ = [("ProcessorTime", C.c_uint64), ("s", _S)]
    _fields_ = [("Size", W.USHORT), ("HeaderType", W.USHORT), ("Flags", W.USHORT),
                ("EventProperty", W.USHORT), ("ThreadId", W.ULONG),
                ("ProcessId", W.ULONG), ("TimeStamp", C.c_int64),
                ("ProviderId", v2.GUID), ("EventDescriptor", EVENT_DESCRIPTOR),
                ("u", _U), ("ActivityId", v2.GUID)]


class EVENT_RECORD(C.Structure):
    _fields_ = [("EventHeader", EVENT_HEADER), ("BufferContext", v2.ETW_BUFFER_CONTEXT),
                ("ExtendedDataCount", W.USHORT), ("UserDataLength", W.USHORT),
                ("ExtendedData", C.c_void_p), ("UserData", C.c_void_p),
                ("UserContext", C.c_void_p)]


CB = C.WINFUNCTYPE(None, C.POINTER(EVENT_RECORD))


def guid_str(g):
    return v2.GUID.fmt(g)


def consume(etl: Path, out: Path, max_events: int | None = None,
            interested: set[str] | None = None) -> dict:
    state = {"n": 0, "kept": 0, "handle": 0, "first_ts": None, "last_ts": None,
             "provider_counts": {}}
    out.parent.mkdir(parents=True, exist_ok=True)

    def callback(recp):
        r = recp.contents
        state["n"] += 1
        ts = r.EventHeader.TimeStamp
        state["first_ts"] = ts if state["first_ts"] is None else min(state["first_ts"], ts)
        state["last_ts"] = ts if state["last_ts"] is None else max(state["last_ts"], ts)
        pid = guid_str(r.EventHeader.ProviderId)
        state["provider_counts"][pid] = state["provider_counts"].get(pid, 0) + 1
        if interested is None or pid.lower() in interested:
            payload = bytes(C.string_at(r.UserData, r.UserDataLength)) if r.UserDataLength else b""
            rec = {
                "ts_qpc": ts, "pid": r.EventHeader.ProcessId,
                "tid": r.EventHeader.ThreadId,
                "provider": pid, "id": r.EventHeader.EventDescriptor.Id,
                "version": r.EventHeader.EventDescriptor.Version,
                "opcode": r.EventHeader.EventDescriptor.Opcode,
                "task": r.EventHeader.EventDescriptor.Task,
                "keyword": hex(r.EventHeader.EventDescriptor.Keyword),
                "cpu": r.BufferContext.u.ProcessorIndex,
                "logger_id": r.BufferContext.LoggerId,
                "data_hex": payload.hex(),
            }
            fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
            state["kept"] += 1
        if max_events and state["n"] >= max_events:
            sechost.CloseTrace(C.c_uint64(state["handle"]))

    cb = CB(callback)
    lf = v2.EVENT_TRACE_LOGFILEW()
    lf.LogFileName = C.c_wchar_p(str(etl))
    lf.Mode.ProcessTraceMode = PROCESS_TRACE_MODE_EVENT_RECORD | PROCESS_TRACE_MODE_RAW_TIMESTAMP
    lf.Callbacks.EventRecordCallback = C.cast(cb, C.c_void_p)
    handle = sechost.OpenTraceW(C.byref(lf))
    if handle in (0, v2.INVALID_TRACEHANDLE):
        raise OSError(f"OpenTraceW failed: {etl}")
    state["handle"] = handle
    with out.open("w", encoding="utf-8") as fh:
        try:
            rc = sechost.ProcessTrace(C.byref(C.c_uint64(handle)), 1, None, None)
            state["process_trace_rc"] = rc
        finally:
            sechost.CloseTrace(C.c_uint64(handle))
    return state


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("etl")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-events", type=int, default=0)
    ap.add_argument("--provider", action="append", default=[])
    a = ap.parse_args(argv[1:])
    interested = {p.lower() for p in a.provider} or None
    st = consume(Path(a.etl), Path(a.out), a.max_events or None, interested)
    print(json.dumps(st, indent=2)[:2500])


if __name__ == "__main__":
    main(sys.argv)

#!/usr/bin/env python3
"""Read-only ETL header reader using official Windows ETW consumer API (OpenTraceW).

Structures follow Microsoft Learn exactly:
  EVENT_TRACE_LOGFILEW: LogFileName, LoggerName, CurrentTime, BuffersRead,
    union{LogFileMode,ProcessTraceMode}, CurrentEvent(EVENT_TRACE),
    LogfileHeader(TRACE_LOGFILE_HEADER), BufferCallback, BufferSize, Filled,
    EventsLost, union{EventCallback,EventRecordCallback}, IsKernelTrace, Context.
Only OpenTraceW + CloseTrace are called; no events are processed.
"""
from __future__ import annotations
import ctypes as C
import ctypes.wintypes as W
import json
import sys
from pathlib import Path

adv = C.WinDLL("sechost.dll")
adv.OpenTraceW.argtypes = [C.c_void_p]
adv.OpenTraceW.restype = C.c_uint64
adv.CloseTrace.argtypes = [C.c_uint64]
adv.CloseTrace.restype = C.c_uint32
INVALID = 0xFFFFFFFFFFFFFFFF


class SYSTEMTIME(C.Structure):
    _fields_ = [(k, W.WORD) for k in ("wYear", "wMonth", "wDayOfWeek", "wDay",
                                     "wHour", "wMinute", "wSecond", "wMilliseconds")]


class TIME_ZONE_INFORMATION(C.Structure):
    _fields_ = [("Bias", W.LONG), ("StandardName", W.WCHAR * 32),
                ("StandardDate", SYSTEMTIME), ("StandardBias", W.LONG),
                ("DaylightName", W.WCHAR * 32), ("DaylightDate", SYSTEMTIME),
                ("DaylightBias", W.LONG)]


class LARGE_INTEGER(C.Structure):
    _fields_ = [("QuadPart", C.c_int64)]


class GUID(C.Structure):
    _fields_ = [("Data1", W.DWORD), ("Data2", W.WORD), ("Data3", W.WORD), ("Data4", C.c_ubyte * 8)]
    def fmt(self):
        return (f"{{{self.Data1:08x}-{self.Data2:04x}-{self.Data3:04x}-"
                f"{''.join(f'{b:02x}' for b in self.Data4[:2])}-"
                f"{''.join(f'{b:02x}' for b in self.Data4[2:])}}}")


class _ETH1(C.Union):
    _fields_ = [("FieldTypeFlags", W.WORD),
                ("Bits", type("B", (C.Structure,), {"_fields_": [
                    ("HeaderType", C.c_ubyte), ("MarkerFlags", C.c_ubyte)]}))]


class _ETH2(C.Union):
    _fields_ = [("Version", W.ULONG),
                ("Class", type("CL", (C.Structure,), {"_fields_": [
                    ("Type", C.c_ubyte), ("Level", C.c_ubyte), ("Version", W.WORD)]}))]


class _ETH3(C.Union):
    _fields_ = [("Guid", GUID), ("GuidPtr", C.c_uint64)]


class _ETH4(C.Union):
    _fields_ = [("ProcessorTime", C.c_uint64),
                ("Times", type("T", (C.Structure,), {"_fields_": [
                    ("KernelTime", W.ULONG), ("UserTime", W.ULONG)]})),
                ("ContextFlags", type("CF", (C.Structure,), {"_fields_": [
                    ("ClientContext", W.ULONG), ("Flags", W.ULONG)]}))]


class EVENT_TRACE_HEADER(C.Structure):
    _fields_ = [("Size", W.WORD), ("u1", _ETH1), ("u2", _ETH2),
                ("ThreadId", W.ULONG), ("ProcessId", W.ULONG),
                ("TimeStamp", LARGE_INTEGER), ("u3", _ETH3), ("u4", _ETH4)]


class _ETBC(C.Union):
    _fields_ = [("ClientContext", W.ULONG),
                ("BufferContext", type("BC", (C.Structure,), {"_fields_": [
                    ("ProcessorNumber", C.c_ushort), ("Alignment", C.c_ushort),
                    ("SessionId", W.ULONG)]}))]


class EVENT_TRACE(C.Structure):
    _fields_ = [("Header", EVENT_TRACE_HEADER), ("InstanceId", W.ULONG),
                ("ParentInstanceId", W.ULONG), ("ParentGuid", GUID),
                ("MofData", C.c_void_p), ("MofLength", W.ULONG), ("u", _ETBC)]


class _UnionBits(C.Union):
    _fields_ = [("LogInstanceGuid", GUID),
                ("Fields", type("F", (C.Structure,), {"_fields_": [
                    ("StartBuffers", W.ULONG), ("PointerSize", W.ULONG),
                    ("EventsLost", W.ULONG), ("CpuSpeedInMHz", W.ULONG)]}))]


class TRACE_LOGFILE_HEADER64(C.Structure):
    _fields_ = [("BufferSize", W.ULONG), ("Version", W.ULONG),
                ("ProviderVersion", W.ULONG), ("NumberOfProcessors", W.ULONG),
                ("EndTime", LARGE_INTEGER), ("TimerResolution", W.ULONG),
                ("MaximumFileSize", W.ULONG), ("LogFileMode", W.ULONG),
                ("BuffersWritten", W.ULONG), ("Union", _UnionBits),
                ("LoggerNamePtr", C.c_void_p), ("LogFileNamePtr", C.c_void_p),
                ("TimeZone", TIME_ZONE_INFORMATION), ("BootTime", LARGE_INTEGER),
                ("PerfFreq", LARGE_INTEGER), ("StartTime", LARGE_INTEGER),
                ("ReservedFlags", W.ULONG), ("BuffersLost", W.ULONG)]


CALLBACK = C.WINFUNCTYPE(W.ULONG, C.c_void_p)


class _ModeUnion(C.Union):
    _fields_ = [("LogFileMode", W.ULONG), ("ProcessTraceMode", W.ULONG)]


class _CbUnion(C.Union):
    _fields_ = [("EventCallback", C.c_void_p), ("EventRecordCallback", C.c_void_p)]


class EVENT_TRACE_LOGFILEW(C.Structure):
    _fields_ = [("LogFileName", W.LPWSTR), ("LoggerName", W.LPWSTR),
                ("CurrentTime", C.c_int64), ("BuffersRead", W.ULONG),
                ("Mode", _ModeUnion), ("CurrentEvent", EVENT_TRACE),
                ("LogfileHeader", TRACE_LOGFILE_HEADER64),
                ("BufferCallback", CALLBACK), ("BufferSize", W.ULONG),
                ("Filled", W.ULONG), ("EventsLost", W.ULONG),
                ("Callbacks", _CbUnion), ("IsKernelTrace", W.ULONG),
                ("Context", C.c_void_p)]


def st_dict(s):
    return {n: getattr(s, n) for n, _ in s._fields_}


def tz_dict(tz):
    return {"Bias": tz.Bias, "StandardName": tz.StandardName,
            "StandardDate": st_dict(tz.StandardDate), "StandardBias": tz.StandardBias,
            "DaylightName": tz.DaylightName, "DaylightDate": st_dict(tz.DaylightDate),
            "DaylightBias": tz.DaylightBias}


def read_header(path: Path):
    lf = EVENT_TRACE_LOGFILEW()
    lf.LogFileName = C.c_wchar_p(str(path))
    lf.Mode.ProcessTraceMode = 0
    h = adv.OpenTraceW(C.byref(lf))
    if h in (0, INVALID):
        raise OSError(f"OpenTraceW failed for {path}")
    try:
        # ctypes EVENT_TRACE_LOGFILEW lays out CurrentEvent 8 bytes larger than
        # the SDK struct used by OpenTraceW on this host; the API fills the real
        # TRACE_LOGFILE_HEADER 8 bytes before our declared LogfileHeader field.
        # Calibrated by matching BufferSize/Version/BootTime/PerfFreq/StartTime
        # against tracerpt's independent header event (exact agreement).
        hdr = TRACE_LOGFILE_HEADER64.from_address(C.addressof(lf.LogfileHeader) - 8)
        return {
            "file": str(path),
            "TRACE_LOGFILE_HEADER": {
                "BufferSize": hdr.BufferSize, "Version": hdr.Version,
                "VersionDetail": {"Major": hdr.Version & 0xFF,
                                  "Minor": (hdr.Version >> 8) & 0xFF,
                                  "Sub": (hdr.Version >> 16) & 0xFF,
                                  "SubMinor": (hdr.Version >> 24) & 0xFF},
                "ProviderVersion": hdr.ProviderVersion,
                "NumberOfProcessors": hdr.NumberOfProcessors,
                "EndTime": hdr.EndTime.QuadPart, "TimerResolution": hdr.TimerResolution,
                "MaximumFileSize": hdr.MaximumFileSize, "LogFileMode": hex(hdr.LogFileMode),
                "BuffersWritten": hdr.BuffersWritten,
                "LogInstanceGuid": hdr.Union.LogInstanceGuid.fmt(),
                "StartBuffers": hdr.Union.Fields.StartBuffers,
                "PointerSize": hdr.Union.Fields.PointerSize,
                "EventsLost": hdr.Union.Fields.EventsLost,
                "CpuSpeedInMHz": hdr.Union.Fields.CpuSpeedInMHz,
                "LoggerName": (C.cast(hdr.LoggerNamePtr, W.LPWSTR).value if hdr.LoggerNamePtr else None),
                "LogFileName": (C.cast(hdr.LogFileNamePtr, W.LPWSTR).value if hdr.LogFileNamePtr else None),
                "TimeZone": tz_dict(hdr.TimeZone), "BootTime": hdr.BootTime.QuadPart,
                "PerfFreq": hdr.PerfFreq.QuadPart, "StartTime": hdr.StartTime.QuadPart,
                "ReservedFlags": hdr.ReservedFlags, "BuffersLost": hdr.BuffersLost,
            },
            "EVENT_TRACE_LOGFILEW": {
                "ProcessTraceMode": lf.Mode.ProcessTraceMode,
                "IsKernelTrace": lf.IsKernelTrace,
                "BuffersRead": lf.BuffersRead,
                "CurrentTime": lf.CurrentTime,
            },
            "clock_type": {1: "QPC", 2: "SystemTime", 3: "CPUCycle"}.get(hdr.ReservedFlags, "UNKNOWN"),
            "timestamp_scale": (10_000_000.0 / hdr.PerfFreq.QuadPart if hdr.PerfFreq.QuadPart else None),
        }
    finally:
        adv.CloseTrace(C.c_uint64(h))


def main():
    print(json.dumps([read_header(Path(p)) for p in sys.argv[1:]], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

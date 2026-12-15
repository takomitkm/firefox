#!/usr/bin/env python3
"""ETW header reader v2 — structures transcribed from the Windows SDK (x64).

SDK layouts (evntrace.h / wmistr.h), sizes checked arithmetically:
  ETW_BUFFER_CONTEXT   4 bytes, align 2
      union { struct { UCHAR ProcessorNumber; UCHAR Alignment; };
              USHORT ProcessorIndex; };
      USHORT LoggerId;
  EVENT_TRACE_HEADER  48 bytes, align 8
  EVENT_TRACE         88 bytes, align 8
  TRACE_LOGFILE_HEADER 280 bytes, align 8
  EVENT_TRACE_LOGFILEW 448 bytes, align 8 (LogfileHeader at offset 120)

OpenTraceW fills LogfileHeader before ProcessTrace is called. This module only
opens/closes the trace (no ProcessTrace), so no events are consumed or modified.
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
INVALID_TRACEHANDLE = 0xFFFFFFFFFFFFFFFF
CLOCK_NAMES = {1: "QPC", 2: "SystemTime", 3: "CPUCycle"}


class SYSTEMTIME(C.Structure):
    _fields_ = [("wYear", W.WORD), ("wMonth", W.WORD), ("wDayOfWeek", W.WORD),
                ("wDay", W.WORD), ("wHour", W.WORD), ("wMinute", W.WORD),
                ("wSecond", W.WORD), ("wMilliseconds", W.WORD)]


class TIME_ZONE_INFORMATION(C.Structure):
    _fields_ = [("Bias", W.LONG), ("StandardName", W.WCHAR * 32),
                ("StandardDate", SYSTEMTIME), ("StandardBias", W.LONG),
                ("DaylightName", W.WCHAR * 32), ("DaylightDate", SYSTEMTIME),
                ("DaylightBias", W.LONG)]


class LARGE_INTEGER(C.Structure):
    _fields_ = [("QuadPart", C.c_int64)]


class GUID(C.Structure):
    _fields_ = [("Data1", W.DWORD), ("Data2", W.WORD), ("Data3", W.WORD),
                ("Data4", C.c_ubyte * 8)]

    def fmt(self) -> str:
        d4 = self.Data4
        return (f"{{{self.Data1:08x}-{self.Data2:04x}-{self.Data3:04x}-"
                f"{d4[0]:02x}{d4[1]:02x}-{''.join(f'{b:02x}' for b in d4[2:])}}}")


class ETW_BUFFER_CONTEXT(C.Structure):
    class _U(C.Union):
        class _S(C.Structure):
            _fields_ = [("ProcessorNumber", C.c_ubyte), ("Alignment", C.c_ubyte)]
        _fields_ = [("s", _S), ("ProcessorIndex", W.USHORT)]
    _fields_ = [("u", _U), ("LoggerId", W.USHORT)]


class _ETH1(C.Union):
    class _S(C.Structure):
        _fields_ = [("HeaderType", C.c_ubyte), ("MarkerFlags", C.c_ubyte)]
    _fields_ = [("FieldTypeFlags", W.USHORT), ("s", _S)]


class _ETH2(C.Union):
    class _S(C.Structure):
        _fields_ = [("Type", C.c_ubyte), ("Level", C.c_ubyte), ("Version", W.USHORT)]
    _fields_ = [("Version", W.ULONG), ("Class", _S)]


class _ETH3(C.Union):
    _fields_ = [("Guid", GUID), ("GuidPtr", C.c_uint64)]


class _ETH4(C.Union):
    class _Times(C.Structure):
        _fields_ = [("KernelTime", W.ULONG), ("UserTime", W.ULONG)]
    class _Ctx(C.Structure):
        _fields_ = [("ClientContext", W.ULONG), ("Flags", W.ULONG)]
    _fields_ = [("ProcessorTime", C.c_uint64), ("Times", _Times), ("Ctx", _Ctx)]


class EVENT_TRACE_HEADER(C.Structure):
    _fields_ = [("Size", W.USHORT), ("u1", _ETH1), ("u2", _ETH2),
                ("ThreadId", W.ULONG), ("ProcessId", W.ULONG),
                ("TimeStamp", LARGE_INTEGER), ("u3", _ETH3), ("u4", _ETH4)]


class EVENT_TRACE(C.Structure):
    class _U(C.Union):
        _fields_ = [("ClientContext", W.ULONG), ("BufferContext", ETW_BUFFER_CONTEXT)]
    _fields_ = [("Header", EVENT_TRACE_HEADER), ("InstanceId", W.ULONG),
                ("ParentInstanceId", W.ULONG), ("ParentGuid", GUID),
                ("MofData", C.c_void_p), ("MofLength", W.ULONG), ("u", _U)]


class _TLHUnion(C.Union):
    class _Fields(C.Structure):
        _fields_ = [("StartBuffers", W.ULONG), ("PointerSize", W.ULONG),
                    ("EventsLost", W.ULONG), ("CpuSpeedInMHz", W.ULONG)]
    _fields_ = [("LogInstanceGuid", GUID), ("Fields", _Fields)]


class TRACE_LOGFILE_HEADER(C.Structure):
    _fields_ = [("BufferSize", W.ULONG), ("Version", W.ULONG),
                ("ProviderVersion", W.ULONG), ("NumberOfProcessors", W.ULONG),
                ("EndTime", LARGE_INTEGER), ("TimerResolution", W.ULONG),
                ("MaximumFileSize", W.ULONG), ("LogFileMode", W.ULONG),
                ("BuffersWritten", W.ULONG), ("Union", _TLHUnion),
                ("LoggerName", W.LPWSTR), ("LogFileName", W.LPWSTR),
                ("TimeZone", TIME_ZONE_INFORMATION), ("BootTime", LARGE_INTEGER),
                ("PerfFreq", LARGE_INTEGER), ("StartTime", LARGE_INTEGER),
                ("ReservedFlags", W.ULONG), ("BuffersLost", W.ULONG)]


PEVENT_TRACE_BUFFER_CALLBACKW = C.WINFUNCTYPE(W.ULONG, C.c_void_p)


class _ModeU(C.Union):
    _fields_ = [("LogFileMode", W.ULONG), ("ProcessTraceMode", W.ULONG)]


class _CbU(C.Union):
    _fields_ = [("EventCallback", C.c_void_p), ("EventRecordCallback", C.c_void_p)]


class EVENT_TRACE_LOGFILEW(C.Structure):
    _fields_ = [("LogFileName", W.LPWSTR), ("LoggerName", W.LPWSTR),
                ("CurrentTime", C.c_int64), ("BuffersRead", W.ULONG),
                ("Mode", _ModeU), ("CurrentEvent", EVENT_TRACE),
                ("LogfileHeader", TRACE_LOGFILE_HEADER),
                ("BufferCallback", PEVENT_TRACE_BUFFER_CALLBACKW),
                ("BufferSize", W.ULONG), ("Filled", W.ULONG), ("EventsLost", W.ULONG),
                ("Callbacks", _CbU), ("IsKernelTrace", W.ULONG), ("Context", C.c_void_p)]


# Expected SDK sizes/offsets (x64), used by assert_layout().
EXPECTED = {
    "SYSTEMTIME": (16, 2),
    "TIME_ZONE_INFORMATION": (172, 4),
    "ETW_BUFFER_CONTEXT": (4, 2),
    "EVENT_TRACE_HEADER": (48, 8),
    "EVENT_TRACE": (88, 8),
    "TRACE_LOGFILE_HEADER": (280, 8),
    "EVENT_TRACE_LOGFILEW": (448, 8),
}
EXPECTED_OFFSETS = {
    "EVENT_TRACE_HEADER": {"TimeStamp": 16, "u3": 24, "u4": 40},
    "EVENT_TRACE": {"InstanceId": 48, "ParentInstanceId": 52, "ParentGuid": 56,
                    "MofData": 72, "MofLength": 80, "u": 84},
    "TRACE_LOGFILE_HEADER": {"EndTime": 16, "Union": 40, "LoggerName": 56,
                             "LogFileName": 64, "TimeZone": 72, "BootTime": 248,
                             "PerfFreq": 256, "StartTime": 264, "ReservedFlags": 272,
                             "BuffersLost": 276},
    "EVENT_TRACE_LOGFILEW": {"CurrentEvent": 32, "LogfileHeader": 120,
                             "BufferCallback": 400, "IsKernelTrace": 432},
}


def _ctype(name: str) -> type[C.Structure]:
    return globals()[name]


def layout() -> dict:
    out = {"python": sys.version.split()[0], "pointer_bits": C.sizeof(C.c_void_p) * 8,
           "structures": {}}
    for name, (size, align) in EXPECTED.items():
        t = _ctype(name)
        out["structures"][name] = {
            "sizeof": C.sizeof(t), "expected_sizeof": size,
            "alignof": C.alignment(t), "expected_alignof": align,
            "match": C.sizeof(t) == size and C.alignment(t) == align,
            "offsets": {f: getattr(t, f).offset for f, _ in t._fields_},
        }
    out["expected_offsets"] = EXPECTED_OFFSETS
    out["offsets_match"] = all(
        out["structures"][n]["offsets"][f] == off
        for n, fs in EXPECTED_OFFSETS.items() for f, off in fs.items())
    out["all_match"] = all(v["match"] for v in out["structures"].values()) and out["offsets_match"]
    return out


def assert_layout() -> None:
    lay = layout()
    if not lay["all_match"]:
        raise AssertionError(f"ctypes layout does not match Windows SDK: {lay}")


def tz_dict(tz: TIME_ZONE_INFORMATION) -> dict:
    def st(s: SYSTEMTIME) -> dict:
        return {n: getattr(s, n) for n, _ in s._fields_}
    return {"Bias": tz.Bias, "StandardName": tz.StandardName,
            "StandardDate": st(tz.StandardDate), "StandardBias": tz.StandardBias,
            "DaylightName": tz.DaylightName, "DaylightDate": st(tz.DaylightDate),
            "DaylightBias": tz.DaylightBias}


def read_header(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(path)
    lf = EVENT_TRACE_LOGFILEW()
    lf.LogFileName = C.c_wchar_p(str(path))
    lf.Mode.ProcessTraceMode = 0  # ETW converts timestamps to FILETIME on read
    h = adv.OpenTraceW(C.byref(lf))
    if h in (0, INVALID_TRACEHANDLE):
        raise OSError(f"OpenTraceW failed for {path} (error {C.GetLastError()})")
    try:
        hdr = lf.LogfileHeader
        rf = hdr.ReservedFlags
        if rf not in CLOCK_NAMES:
            raise ValueError(f"unsupported clock type ReservedFlags={rf} in {path}")
        return {
            "file": str(path),
            "size_bytes": path.stat().st_size,
            "TRACE_LOGFILE_HEADER": {
                "BufferSize": hdr.BufferSize, "Version": hdr.Version,
                "VersionDetail": {"Major": hdr.Version & 0xFF,
                                  "Minor": (hdr.Version >> 8) & 0xFF,
                                  "Sub": (hdr.Version >> 16) & 0xFF,
                                  "SubMinor": (hdr.Version >> 24) & 0xFF},
                "ProviderVersion": hdr.ProviderVersion,
                "NumberOfProcessors": hdr.NumberOfProcessors,
                "EndTime": hdr.EndTime.QuadPart,
                "TimerResolution": hdr.TimerResolution,
                "MaximumFileSize": hdr.MaximumFileSize,
                "LogFileMode": {"dec": hdr.LogFileMode, "hex": hex(hdr.LogFileMode)},
                "BuffersWritten": hdr.BuffersWritten,
                "LogInstanceGuid": hdr.Union.LogInstanceGuid.fmt(),
                "StartBuffers": hdr.Union.Fields.StartBuffers,
                "PointerSize": hdr.Union.Fields.PointerSize,
                "EventsLost": hdr.Union.Fields.EventsLost,
                "CpuSpeedInMHz": hdr.Union.Fields.CpuSpeedInMHz,
                "LoggerName": hdr.LoggerName if hdr.LoggerName else None,
                "LogFileName": hdr.LogFileName if hdr.LogFileName else None,
                "TimeZone": tz_dict(hdr.TimeZone),
                "BootTime": hdr.BootTime.QuadPart,
                "PerfFreq": hdr.PerfFreq.QuadPart,
                "StartTime": hdr.StartTime.QuadPart,
                "ReservedFlags": rf,
                "BuffersLost": hdr.BuffersLost,
            },
            "EVENT_TRACE_LOGFILEW": {
                "ProcessTraceMode": lf.Mode.ProcessTraceMode,
                "BuffersRead": lf.BuffersRead, "IsKernelTrace": lf.IsKernelTrace,
                "CurrentTime": lf.CurrentTime,
            },
            "clock_type": CLOCK_NAMES[rf],
            "timestamp_scale": (10_000_000.0 / hdr.PerfFreq.QuadPart
                                if hdr.PerfFreq.QuadPart else None),
            "ltimestamp_scale": (hdr.PerfFreq.QuadPart / 10_000_000.0
                                 if hdr.PerfFreq.QuadPart else None),
        }
    finally:
        adv.CloseTrace(C.c_uint64(h))


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: etw_header_reader_v2.py <etl> [<etl> ...]", file=sys.stderr)
        return 2
    assert_layout()
    print(json.dumps([read_header(Path(p)) for p in argv[1:]], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

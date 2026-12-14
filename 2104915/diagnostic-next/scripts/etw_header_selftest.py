#!/usr/bin/env python3
"""Self-test for the official-API ETL header reader and findall tuple handling.

Tests:
  1. findall with 1/2/multiple groups returns tuples, never match objects.
  2. finditer returns match objects with .group/.span.
  3. all three reference ETLs: OpenTraceW succeeds, header fields agree with
     tracerpt XML values (BufferSize/Version/ProviderVersion/BootTime/PerfFreq/
     StartTime/ReservedFlags), TimeZone fully populated, EventsLost/BuffersLost read.
"""
from __future__ import annotations
import importlib.util
import json
import re
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "hdr", "S:/apps/llm/agentwork/.tmp/diagnostic-next-work/etw_header_reader.py")
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)
WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")


def test_findall():
    s = '<Data Name="BootTime"> 134414992895000000</Data>'
    one = re.findall(r'<Data Name="([^"]*)"', s)
    assert one == ["BootTime"] and isinstance(one[0], str)
    two = re.findall(r'<Data Name="([^"]*)">\s*([^<]*)</Data>', s)
    assert two == [("BootTime", "134414992895000000")]
    assert isinstance(two[0], tuple)
    three = re.findall(r'(Name)=(["\'])([^"\']+)', '<Data Name="BootTime">')
    assert three == [("Name", '"', "BootTime")]
    matches = list(re.finditer(r'<Data Name="([^"]*)">\s*([^<]*)</Data>', s))
    assert len(matches) == 1 and matches[0].group(1) == "BootTime"
    assert matches[0].span(2)[0] > 0
    # empty / missing / duplicate
    assert re.findall(r'<Data Name="([^"]*)"', "") == []
    dup = re.findall(r'<Data Name="([^"]*)">', s + s)
    assert dup == ["BootTime", "BootTime"]
    print("PASS findall/finditer tuple handling (1/2/3 groups, empty, duplicate)")


def test_headers():
    ref = {
        "ffipc-b1-warm-r1.etl": dict(BufferSize=1048576, Version=131082,
                                     ProviderVersion=26300, EndTime=134417356273119326,
                                     BootTime=134414992895000000, PerfFreq=10000000,
                                     StartTime=134417356112245029, ReservedFlags=1),
        "ffipc-b1-warm-r2.etl": dict(BufferSize=1048576, Version=131082,
                                     ProviderVersion=26300, EndTime=134417356974401699,
                                     BootTime=134414992895000000, PerfFreq=10000000,
                                     StartTime=134417356801369704, ReservedFlags=1),
        "ffipc-b1-warm-r3.etl": dict(BufferSize=1048576, Version=131082,
                                     ProviderVersion=26300, EndTime=134417357303877993,
                                     BootTime=134414992895000000, PerfFreq=10000000,
                                     StartTime=134417357134363234, ReservedFlags=1),
    }
    out = {}
    for name, expected in ref.items():
        h = mod.read_header(WS / "etl" / name)
        hdr = h["TRACE_LOGFILE_HEADER"]
        for k, v in expected.items():
            assert hdr[k] == v, f"{name}.{k}: {hdr[k]} != {v}"
        assert hdr["TimeZone"]["Bias"] == -480
        assert hdr["TimeZone"]["StandardName"] == "@tzres.dll,-602"
        assert hdr["TimeZone"]["DaylightBias"] == -60
        assert "StandardDate" in hdr["TimeZone"] and "DaylightDate" in hdr["TimeZone"]
        assert h["clock_type"] == "QPC" and h["timestamp_scale"] == 1.0
        assert "EventsLost" in hdr and "BuffersLost" in hdr and "BuffersWritten" in hdr
        out[name] = {"events_lost": hdr["EventsLost"],
                     "buffers_lost": hdr["BuffersLost"],
                     "buffers_written": hdr["BuffersWritten"]}
        print(f"PASS {name}: header matches tracerpt + TimeZone Bias=-480 QPC scale=1")
    (Path("S:/apps/llm/agentwork/.tmp/diagnostic-next-work") / "header-selftest.json").write_text(
        json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    test_findall()
    test_headers()
    print("ALL SELFTESTS PASS")

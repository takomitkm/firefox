#!/usr/bin/env python3
"""Phase-22 selftest: SDK layout, findall edge cases, 7 ETL headers, error paths.

usage: selftest_etw_v2.py <etl-dir> <json-out-dir>
"""
from __future__ import annotations
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("v2", HERE / "etw_header_reader_v2.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def test_findall():
    s = '<Data Name="BootTime"> 134414992895000000</Data>'
    one = re.findall(r'<Data Name="([^"]*)"', s)
    two = re.findall(r'<Data Name="([^"]*)">\s*([^<]*)</Data>', s)
    three = re.findall(r'(Name)=(["\'])([^"\']+)', '<Data Name="BootTime">')
    assert one == ["BootTime"] and isinstance(one[0], str)
    assert two == [("BootTime", "134414992895000000")] and isinstance(two[0], tuple)
    assert three == [("Name", '"', "BootTime")]
    assert re.findall(r'<Data Name="([^"]*)"', "") == []
    assert re.findall(r'<Data Name="([^"]*)">', s + s) == ["BootTime", "BootTime"]
    assert re.findall(r'<Data Name="([^"]*)"', '<Data Name=') == []  # incomplete
    mit = list(re.finditer(r'<Data Name="([^"]*)">\s*([^<]*)</Data>', s))
    assert len(mit) == 1 and mit[0].group(1) == "BootTime" and mit[0].span(2)[0] > 0
    return "PASS: findall 1/2/3 groups, empty, duplicate, incomplete, finditer"


def test_layout():
    lay = m.layout()
    m.assert_layout()
    assert lay["pointer_bits"] == 64
    assert lay["structures"]["ETW_BUFFER_CONTEXT"]["offsets"]["LoggerId"] == 2
    assert lay["structures"]["EVENT_TRACE"]["sizeof"] == 88
    assert m.EVENT_TRACE_LOGFILEW.LogfileHeader.offset == 120
    assert m.TRACE_LOGFILE_HEADER.BootTime.offset == 248
    return lay


def test_errors():
    try:
        m.read_header(Path("S:/definitely/not/here.etl"))
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("missing file did not raise FileNotFoundError")
    return "PASS: invalid ETL path explicit failure"


def main(argv):
    etl_dir, out_dir = Path(argv[1]), Path(argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)
    findings = {"findall": test_findall(), "errors": test_errors(),
                "layout": test_layout()}
    headers, integrity = [], []
    for p in sorted(etl_dir.glob("*.etl")):
        h = m.read_header(p)
        h["sha256"] = sha256(p)
        headers.append(h)
        tlh = h["TRACE_LOGFILE_HEADER"]
        integrity.append({
            "file": p.name, "sha256": h["sha256"], "bytes": p.stat().st_size,
            "events_lost": tlh["EventsLost"], "buffers_lost": tlh["BuffersLost"],
            "buffers_written": tlh["BuffersWritten"],
            "properly_closed": tlh["EndTime"] != 0,
            "duration_s": round((tlh["EndTime"] - tlh["StartTime"]) / 1e7, 3),
            "clock_type": h["clock_type"], "reserved_flags": tlh["ReservedFlags"],
            "perf_freq": tlh["PerfFreq"], "timezone_bias": tlh["TimeZone"]["Bias"],
        })
        assert tlh["ReservedFlags"] == 1 and h["clock_type"] == "QPC"
        assert tlh["PerfFreq"] == 10_000_000 and h["timestamp_scale"] == 1.0
        assert tlh["TimeZone"]["Bias"] == -480
        assert tlh["EventsLost"] == 0 and tlh["BuffersLost"] == 0
        assert tlh["EndTime"] >= tlh["StartTime"]
        print(f"PASS {p.name}: header+integrity sha256={h['sha256'][:12]}", flush=True)
    (out_dir / "etl-abi-layout.json").write_text(
        json.dumps(findings, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "etl-header-v2.json").write_text(
        json.dumps(headers, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "etl-integrity-v2.json").write_text(
        json.dumps(integrity, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"ALL SELFTESTS PASS: {len(headers)} ETLs")


if __name__ == "__main__":
    main(sys.argv)

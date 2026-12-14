#!/usr/bin/env python3
"""Strict QPC bridge audit for B1 warm runs. Read-only; no capture, no rewrites."""
from pathlib import Path
import datetime as dt
import json
import re

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
RX_DATA = re.compile(r'<Data Name="([^"]*)"[^>]*>(.*?)</Data>')
RX_TM = re.compile(r'<TimeCreated[^>]*SystemTime="([^"]*)"')
RX_EVT = re.compile(r"<Event\b", re.S)
EPOCH_DIFF_100NS = 11644473600 * 10_000_000

RUNS = {
    "b1-warm-r1": {"pid": 39620},
    "b1-warm-r2": {"pid": 34284},
    "b1-warm-r3": {"pid": 36440},
}


def parse_header(xml_path):
    """Read first event's EventData and SystemTime (ETW session header event)."""
    hdr = {}
    tm = None
    with xml_path.open("r", encoding="utf-8", errors="replace") as fh:
        block = []
        for line in fh:
            block.append(line)
            if line.lstrip().startswith("</Event>"):
                text = "".join(block)
                m = RX_TM.search(text)
                if m:
                    tm = m.group(1)
                for k, v in RX_DATA.findall(text):
                    hdr[k.strip()] = v.strip()
                break
    return hdr, tm


def qpc_to_unix_ms(qpc_ticks):
    return qpc_ticks / 10_000.0 - 11644473600 * 1000.0


def iso_to_unix_ms(s):
    # ISO with explicit +07:59 offset; fromisoformat handles colon form on py3.13
    return dt.datetime.fromisoformat(s).timestamp() * 1000.0


def main():
    results = {}
    for tag, cfg in RUNS.items():
        prof = json.loads((WS / "etl" / f"profile-{tag}.json").read_text(encoding="utf-8"))
        meta = prof["meta"]
        st = meta["startTime"]
        qpc = meta["startTimeAsQueryPerformanceCounterValue"]
        hdr, hdr_tm = parse_header(WS / "etl" / f"{tag}-decoded" / "trace.xml")
        boot = int(hdr["BootTime"])
        sess_start = int(hdr["StartTime"])
        freq = int(hdr["PerfFreq"])
        print("=" * 88)
        print(tag, "pid", cfg["pid"])
        print(f" profile meta.startTime (Unix ms)       = {st!r}")
        print(f" profile meta.startTimeAsQPC            = {qpc!r}")
        print(f" profile profilingStartTime (ms)        = {meta.get('profilingStartTime')!r}")
        print(f" ETL header BootTime (ticks)            = {boot}")
        print(f" ETL header StartTime (ticks)           = {sess_start}")
        print(f" ETL header PerfFreq                    = {freq}")
        print(f" ETL header TimeCreated                 = {hdr_tm}")
        sess_unix_ms = qpc_to_unix_ms(sess_start)
        iso_ms = iso_to_unix_ms(hdr_tm)
        print(f" header StartTime -> Unix ms            = {sess_unix_ms:.3f}")
        print(f" header TimeCreated -> Unix ms          = {iso_ms:.3f}")
        print(f" header internal residual               = {sess_unix_ms-iso_ms:+.6f} ms")
        # QPC-as-FILETIME model: profile QPC ticks are in the same 100ns tick domain
        prof_start_as_ft_unix_ms = qpc_to_unix_ms(qpc)
        print(f" profile QPC as FILETIME -> Unix ms     = {prof_start_as_ft_unix_ms:.3f}")
        print(f" profile QPC-as-FT minus meta.startTime = {prof_start_as_ft_unix_ms-st:+.6f} ms")
        print(f" profile QPC minus ETL session start    = {(qpc-sess_start)/10000.0:+.6f} ms")
        results[tag] = {
            "meta_start_unix_ms": st,
            "meta_qpc": qpc,
            "profiling_start_ms": meta.get("profilingStartTime"),
            "etl_boot_ticks": boot,
            "etl_session_start_ticks": sess_start,
            "etl_perf_freq": freq,
            "etl_session_start_unix_ms": sess_unix_ms,
            "etl_header_timecreated": hdr_tm,
            "etl_header_timecreated_unix_ms": iso_ms,
            "profile_qpc_as_filetime_unix_ms": prof_start_as_ft_unix_ms,
            "profile_qpc_minus_meta_ms": prof_start_as_ft_unix_ms - st,
            "profile_qpc_minus_session_start_ms": (qpc - sess_start) / 10000.0,
        }
    out = WS / "reports" / "b1-clock-bridge-audit.json"
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    main()

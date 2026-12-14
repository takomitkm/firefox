#!/usr/bin/env python3
"""Section 5 clock calibration.

Establish the mapping between:
  (A) ETW event HEADER SystemTime (wall-clock, 100ns ticks since 1601, ISO here)
  (B) TraceLogging payload StartTime/EndTime for the SAME marker event
      (QPC-style 100ns tick counter, per-process epoch)
  (C) profiler JSON meta.startTime (ms since profile start) +
      startTimeAsQueryPerformanceCounterValue (raw QPC ticks)
and compute, for a single chosen marker, the offset + residual error so the
cross-process comparison rules are explicit.

We restrict to ONE process (content 11248) because header vs payload within a
single event is same-clock; cross-process header alignment is a separate claim.
"""
import csv
import datetime as dt
import json
import re
from pathlib import Path

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
ROWS = list(csv.DictReader((WS / "etl/dp5-parsed/firefox_events.csv").open(encoding="utf-8-sig")))
prof = json.load((WS / "etl/profile-pilot5.json").open(encoding="utf-8"))


def iso(ns_str: str) -> dt.datetime:
    # tracerpt SystemTime like 2026-12-14T09:24:55.068253600+07:59
    return dt.datetime.fromisoformat(ns_str)


_EPOCH_DIFF_S = 11644473600  # 1601-01-01 -> 1970-01-01
_RXTS = re.compile(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})"
                   r"\.(\d+)([+-]\d{2}):?(\d{2})")


def filetime_ticks(ns_str: str) -> int:
    """Exact 100ns FILETIME ticks from a tracerpt ISO timestamp (integer math,
    applying tz offset). Fraction may be up to 9 digits (ns); we keep the top 7
    (=100ns resolution)."""
    m = _RXTS.match(ns_str)
    if not m:
        raise ValueError(f"unparsed SystemTime {ns_str!r}")
    y, mo, d, h, mi, s, frac, oh, om = m.groups()
    frac7 = (frac + "0000000")[:7]  # -> 100ns units
    sign = -1 if oh.startswith("-") else 1
    hh = int(oh[1:]) if oh[0] in "+-" else int(oh)
    off = dt.timedelta(hours=sign * hh, minutes=sign * int(om))
    aware = dt.datetime(int(y), int(mo), int(d), int(h), int(mi), int(s),
                        tzinfo=dt.timezone(off))
    unix_s = int(aware.timestamp())
    return (unix_s + _EPOCH_DIFF_S) * 10_000_000 + int(frac7)


def main() -> None:
    ipf = [r for r in ROWS if r.get("MarkerName") == "PContent::Msg_InitializeFamily"
           and r["ProcessId"] == "11248"]
    starts = sorted((r for r in ipf if r["Phase"] == "2"), key=lambda r: r["SystemTime"])
    ends = sorted((r for r in ipf if r["Phase"] == "3"), key=lambda r: r["SystemTime"])
    print("=== (A vs B) ETW header SystemTime vs payload ticks, content 11248 ===")
    # The payload StartTime/EndTime are in the SAME 100ns unit as header but a
    # different epoch (QPC). Compute delta header-vs-payload across the block to
    # confirm it's a CONSTANT offset (=> pure epoch shift, no skew).
    pairs = list(zip(starts, ends))
    base = None
    for i, (s, e) in enumerate(pairs, 1):
        hs = iso(s["SystemTime"]); he = iso(e["SystemTime"])
        hs_ticks = filetime_ticks(s["SystemTime"])
        ps = int(s["StartTime"]); pe = int(e["EndTime"])
        header_dur_ms = (he - hs).total_seconds() * 1000.0
        payload_dur_ms = (pe - ps) / 10000.0
        if base is None:
            base = hs_ticks - ps   # ticks offset header->payload epoch
        offs = hs_ticks - ps
        print(f"  tx{i}: header_dur={header_dur_ms:.3f}ms payload_dur={payload_dur_ms:.3f}ms "
              f"Δdur={header_dur_ms - payload_dur_ms:+.4f}ms  epoch_offset(ticks)={offs} "
              f"(drift from tx1={offs - base:+d} ticks = {(offs-base)/1e7*1000:+.4f}ms)")
    print(f"  => unit check: 1 payload tick = 100ns; header tick = 100ns. Constant epoch offset "
          f"= {base} ticks.")

    # (C) profiler JSON
    meta = prof["meta"]
    prof_start_ms = meta["startTime"]
    qpc = meta.get("startTimeAsQueryPerformanceCounterValue")
    print("\n=== (C) profiler JSON meta ===")
    print(f"  meta.startTime (ms epoch) = {prof_start_ms}")
    print(f"  meta.startTimeAsQPC (raw) = {qpc}")
    # content thread markers use thread-local startTime relative to profile start
    content = next((t for t in prof.get("processes", [])
                    if t["threads"][0].get("pid") == 11248), None)
    if content:
        cm = content["meta"]
        print(f"  content proc meta.startTime = {cm.get('startTime')}  "
              f"startTimeAsQPC = {cm.get('startTimeAsQueryPerformanceCounterValue')}")
        print(f"  contentEarliestTime (top meta) = {meta.get('contentEarliestTime')}")

    # Cross-process header offset (parent vs content), computed from header
    # timestamps only (same ETW session => same header clock => valid).
    parent_ipf = [r for r in ROWS if r.get("MarkerName") == "PContent::Msg_InitializeFamily"
                  and r["ProcessId"] == "25436"]
    print(f"\n=== header-only cross-process note ===")
    print(f"  parent(25436) InitializeFamily header markers: {len(parent_ipf)}")
    print("  Header SystemTime is single-session (ETW) so parent/content headers share ONE "
          "absolute clock; payload StartTime/EndTime are per-process QPC epochs and are NOT "
          "directly comparable across processes without this header bridge.")


if __name__ == "__main__":
    main()

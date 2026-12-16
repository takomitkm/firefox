"""Analyze a Chromium trace (DevTools JSON array) for engine-side attribution.

Reads the trace files recorded by the isolation harness and reports, for the
main thread, the layout/style/paint/composite/GC events and their durations, so
a long-frame interval can be attributed to a real engine task rather than guessed.

Usage:
  python analyze_trace.py --trace <chromium-trace-....json> [--top 25]
          [--thread-regex "CrRendererMain"] [--min-ms 0]

Pure stdlib. The trace is a JSON array of {"name","ph","ts","dur","pid","tid",...}
events (Chrome tracing JSON). We aggregate complete events (ph=="X") by name and
summarize per-thread totals for the categories that matter:
  RunTask, FunctionCall, UpdateLayoutTree, Layout, PrePaint, Paint,
  CompositeLayers, GC events (name contains GC / GarbageCollection),
  v8.* (JS), and long tasks (dur >= 50ms).

This is diagnostic aid, not a substitute for the phase metrics.
"""
import argparse
import json
import re
import sys
from collections import defaultdict


def load(trace_path):
    with open(trace_path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict) and "traceEvents" in data:
        return data["traceEvents"]
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trace", required=True)
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument("--thread-regex", default="CrRendererMain")
    ap.add_argument("--min-ms", type=float, default=0.0)
    a = ap.parse_args()

    ev = load(a.trace)
    print(f"trace events: {len(ev)}")

    # Threads present
    threads = defaultdict(int)
    for e in ev:
        if e.get("ph") == "X" and e.get("dur"):
            threads[(e.get("pid"), e.get("tid"))] += 1
    print("threads (pid,tid -> event count):", dict(sorted(threads.items(), key=lambda kv: -kv[1])[:8]))

    pat = re.compile(a.thread_regex)
    # Resolve thread_name metadata first so we can filter to the renderer main.
    thread_names = {}
    for e in ev:
        if e.get("ph") == "M" and e.get("name") == "thread_name":
            args = e.get("args") or {}
            thread_names[(e.get("pid"), e.get("tid"))] = args.get("name", "")
    renderer_mains = {k for k, v in thread_names.items() if pat.search(v or "")}

    # Aggregate complete events (X) by name on the renderer main thread. If no
    # thread_name metadata matched, fall back to all threads (recorded in output).
    by_name = defaultdict(lambda: {"n": 0, "total_us": 0.0, "max_us": 0.0})
    long_tasks = []
    for e in ev:
        if e.get("ph") != "X":
            continue
        dur = e.get("dur") or 0
        if dur <= 0:
            continue
        if renderer_mains and (e.get("pid"), e.get("tid")) not in renderer_mains:
            continue
        name = e.get("name", "")
        s = by_name[name]
        s["n"] += 1
        s["total_us"] += dur
        s["max_us"] = max(s["max_us"], dur)
        if dur >= 50_000:
            long_tasks.append((dur / 1000.0, name, e.get("pid"), e.get("tid")))
    print(f"renderer main threads matched: {len(renderer_mains)}" if renderer_mains
          else "renderer main threads: NOT matched by thread_name (aggregating all threads)")

    # Headline categories.
    headline = ["RunTask", "FunctionCall", "UpdateLayoutTree", "Layout", "PrePaint",
                "Paint", "CompositeLayers", "GCEvent", "MinorGC", "MajorGC",
                "BlinkGC.AtomicPhase", "V8.GC", "v8.callFunction"]
    print("\n=== headline engine events (main thread) ===")
    print(f"{'event':32} {'n':>6} {'total_ms':>10} {'max_ms':>9} {'mean_ms':>9}")
    for nm in headline:
        for name, s in by_name.items():
            if name == nm or (nm == "GCEvent" and ("GC" in name or "Garbage" in name)):
                if s["total_us"] / 1000.0 < a.min_ms:
                    continue
                print(f"{name[:32]:32} {s['n']:>6} {s['total_us']/1000:>10.1f} "
                      f"{s['max_us']/1000:>9.1f} {s['total_us']/s['n']/1000:>9.2f}")

    print(f"\n=== top {a.top} events by total time (main thread) ===")
    for name, s in sorted(by_name.items(), key=lambda kv: -kv[1]["total_us"])[: a.top]:
        print(f"  {name[:60]:60} n={s['n']:>6} total={s['total_us']/1000:>9.1f}ms "
              f"max={s['max_us']/1000:>8.1f}ms")

    print(f"\n=== long tasks (>=50ms) on main thread: {len(long_tasks)} ===")
    for dur_ms, name, pid, tid in sorted(long_tasks, reverse=True)[: a.top]:
        print(f"  {dur_ms:8.1f}ms  {name[:60]}  pid={pid} tid={tid}")

    # Explicitly list whether the key categories are ABSENT (not guessed).
    print("\n=== presence check (absent events are NOT invented) ===")
    for nm in ["Layout", "UpdateLayoutTree", "PrePaint", "Paint", "CompositeLayers", "RunTask"]:
        present = any(n == nm for n in by_name)
        print(f"  {nm:18} {'present' if present else 'ABSENT'}")


if __name__ == "__main__":
    sys.exit(main())

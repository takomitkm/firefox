"""Compare Magpie contributors freeze: historical (pre-virtualization) vs current (post-virtualization).

Reads three result sets and produces a comparison report:
  historical  = controlled-CI FF162+Edge matrix on the Dec-12 pre-virtualization fixture (2688 rows @ 6f4848f0c5)
  cur_all1    = controlled-CI FF162+Edge matrix on the post-virtualization full table (?all=1, 3545 rows)
  cur_default = controlled-CI FF162+Edge matrix on the post-virtualization virtualized default page (2-3 rows)

All three run in ONE controlled CI environment (same Firefox 162 + Edge binary, same
runner), so the era comparison is a controlled A/B. Metrics compared per
(browser, scenario): whole-scenario frame p50/p95/max, over100, and the per-phase
max (fp_max / nav_max / idle_max / interaction max). Longtask and rss are reported
as informational with caveats (FF longtask API unsupported in headless; rss is
sampled on the runner with psutil).

Pure stdlib. Usage:
  python compare_historical_vs_current.py \
    --hist out-hist --cur-all1 out-cur-all1 --cur-default out-cur-default
"""
import argparse
import glob
import json
import os
import statistics


def load_runs(root):
    runs = []
    for f in sorted(glob.glob(os.path.join(root, "**", "run-*.json"), recursive=True)):
        try:
            runs.append(json.load(open(f, encoding="utf-8")))
        except Exception:  # noqa: BLE001
            continue
    return runs


def med(vals):
    vals = [float(v) for v in vals if v not in (None, "", "None")]
    return round(statistics.median(vals), 1) if vals else None


def by_scenario_browser(runs):
    out = {}
    for r in runs:
        key = (r.get("browser"), r.get("scenario"))
        out.setdefault(key, []).append(r)
    return out


def row_summary(cells):
    """cells = list of run dicts for one (browser, scenario). Returns a summary dict."""
    frames = [r.get("frames", {}) for r in cells]
    nav = [r.get("dom", {}).get("nav", {}) for r in cells]
    dom = [r.get("dom", {}) for r in cells]
    phases = [r.get("frame_phases", {}) or {} for r in cells]
    return {
        "n": len(cells),
        "rows": med([d.get("rows") for d in dom]),
        "dcl": med([n.get("dcl") for n in nav]),
        "load": med([n.get("load") for n in nav]),
        "fcp": med([d.get("fcp") for d in dom]),
        "frame_p50": med([f.get("p50_ms") for f in frames]),
        "frame_p95": med([f.get("p95_ms") for f in frames]),
        "frame_max": med([f.get("max_ms") for f in frames]),
        "over100": med([f.get("over100") for f in frames]),
        "over50": med([f.get("over50") for f in frames]),
        "fp_max": med([p.get("first-paint", {}).get("max_ms") for p in phases]),
        "nav_max": med([p.get("nav", {}).get("max_ms") for p in phases]),
        "idle_max": med([p.get("idle", {}).get("max_ms") for p in phases]),
        "fp_over100": med([p.get("first-paint", {}).get("over100") for p in phases]),
    }


def print_table(label, groups, scenarios, browsers):
    print(f"\n=== {label} ===")
    hdr = f"{'scenario':12} {'browser':7} {'rows':>6} {'dcl':>7} {'load':>7} {'fcp':>6} {'f_p50':>7} {'f_p95':>7} {'f_max':>7} {'o100':>5} {'fp_max':>7}"
    print(hdr)
    for s in scenarios:
        for b in browsers:
            cell = groups.get((b, s))
            if not cell:
                continue
            r = row_summary(cell)
            print(f"{s:12} {b:7} {r['rows'] if r['rows'] is not None else '-':>6} "
                  f"{r['dcl'] if r['dcl'] is not None else '-':>7} "
                  f"{r['load'] if r['load'] is not None else '-':>7} "
                  f"{r['fcp'] if r['fcp'] is not None else '-':>6} "
                  f"{r['frame_p50'] if r['frame_p50'] is not None else '-':>7} "
                  f"{r['frame_p95'] if r['frame_p95'] is not None else '-':>7} "
                  f"{r['frame_max'] if r['frame_max'] is not None else '-':>7} "
                  f"{r['over100'] if r['over100'] is not None else '-':>5} "
                  f"{r['fp_max'] if r['fp_max'] is not None else '-':>7}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hist", required=True)
    ap.add_argument("--cur-all1", required=True)
    ap.add_argument("--cur-default", required=True)
    a = ap.parse_args()

    hist = load_runs(a.hist)
    cur_all1 = load_runs(a.cur_all1)
    cur_default = load_runs(a.cur_default)
    print(f"loaded: hist={len(hist)} cur_all1={len(cur_all1)} cur_default={len(cur_default)}")

    scenarios = ["open", "refresh", "idle10s", "scroll_down", "scroll_up", "scroll_10x",
                 "resize", "tab_switch", "back_forward"]
    # The matrix runs Firefox + Edge (never Chrome); 'edge' is the Blink control.
    browsers = ["firefox", "edge"]

    gh = by_scenario_browser(hist)
    g_all1 = by_scenario_browser(cur_all1)
    g_def = by_scenario_browser(cur_default)

    print_table("HISTORICAL (pre-virtualization, 2688 rows @ 6f4848f0c5, controlled CI FF162+Edge)", gh, scenarios, browsers)
    print_table("CURRENT all1 (post-virtualization full table, 3545 rows, controlled CI FF162+Edge)", g_all1, scenarios, browsers)
    print_table("CURRENT default (post-virtualization virtualized, 2-3 rows, controlled CI FF162+Edge)", g_def, scenarios, browsers)

    # Cross-era same-shape comparison: historical full table vs current all1 full table.
    print("\n=== ERA COMPARISON: historical full table vs current all1 full table (frame_max, over100) ===")
    for b in browsers:
        print(f"\n{b}:")
        print(f"{'scenario':12} {'hist_fmax':>10} {'cur_fmax':>10} {'ratio':>7} {'hist_o100':>9} {'cur_o100':>9}")
        for s in scenarios:
            hc = gh.get((b, s))
            cc = g_all1.get((b, s))
            if not hc or not cc:
                continue
            h = row_summary(hc)
            c = row_summary(cc)
            ratio = (c["frame_max"] / h["frame_max"]) if h["frame_max"] else None
            print(f"{s:12} {h['frame_max']:>10} {c['frame_max']:>10} "
                  f"{(round(ratio,2) if ratio is not None else '-'):>7} "
                  f"{h['over100']:>9} {c['over100']:>9}")


if __name__ == "__main__":
    main()

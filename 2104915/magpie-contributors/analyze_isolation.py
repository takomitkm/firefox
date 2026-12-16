"""Analyze the Magpie contributors isolation experiment (2026-12-16).

Reads the isolation-matrix result dirs (one per variant, FF+Edge, historical
fixture-dec12) and produces per-(browser, variant, scenario) phase-split tables:
  nav_max / fp_max / initial_load_max / idle_max / interaction max / whole-scenario max,
plus median/p90/max/std, CPU p95, and replay state. The A->X comparison is the
point: which intervention removes which phase's long frames.

Pure stdlib. Usage:
  python analyze_isolation.py --root <outdir> [--variants A,B,C,D,E1,E2,F,G1,G2]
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


def stats(vals):
    vals = [float(v) for v in vals if v not in (None, "", "None")]
    if not vals:
        return None
    s = sorted(vals)
    n = len(s)
    p90 = s[min(n - 1, int(n * 0.9))]
    sd = statistics.pstdev(s) if n > 1 else 0.0
    return {"n": n, "median": round(statistics.median(s), 1), "p90": round(p90, 1),
            "max": round(s[-1], 1), "min": round(s[0], 1), "sd": round(sd, 1)}


def cell_key(r):
    return (r.get("browser"), r.get("variant", "A"), r.get("scenario"))


def group(runs):
    out = {}
    for r in runs:
        out.setdefault(cell_key(r), []).append(r)
    return out


def pick(cells, getter):
    return [getter(c) for c in cells]


def summarize(groups):
    """Build per-(browser, variant, scenario) phase-split summary."""
    out = {}
    for key, cells in groups.items():
        browser, variant, scen = key
        dom = [c.get("dom", {}) or {} for c in cells]
        ph = [c.get("frame_phases", {}) or {} for c in cells]
        sys_ = [c.get("system", {}) or {} for c in cells]
        fp = [p.get("first-paint", {}).get("max_ms") for p in ph]
        nav = [p.get("nav", {}).get("max_ms") for p in ph]
        il = [c.get("initial_load_max_ms") for c in cells]
        idle = [p.get("idle", {}).get("max_ms") for p in ph]
        scroll = [p.get("scroll", {}).get("max_ms") for p in ph]
        resize = [p.get("resize", {}).get("max_ms") for p in ph]
        tabsw = [p.get("tab_switch", {}).get("max_ms") for p in ph]
        bf = [p.get("back_forward", {}).get("max_ms") for p in ph]
        whole = [c.get("frames", {}).get("max_ms") for c in cells]
        inter = []
        for c in cells:
            p = c.get("frame_phases", {}) or {}
            cands = [p.get(k, {}).get("max_ms") for k in ("scroll", "resize", "tab_switch", "back_forward")]
            cands = [v for v in cands if v is not None]
            inter.append(max(cands) if cands else None)
        replay = [c.get("dom", {}).get("replay") for c in cells]
        out[key] = {
            "n": len(cells),
            "nav_max": stats(nav), "fp_max": stats(fp), "initial_load_max": stats(il),
            "idle_max": stats(idle), "interaction_max": stats(inter),
            "scroll_max": stats(scroll), "resize_max": stats(resize),
            "tab_switch_max": stats(tabsw), "back_forward_max": stats(bf),
            "whole_max": stats(whole),
            "cpu_p95": stats([s.get("cpu_p95") for s in sys_]),
            "rss_peak_mb": stats([s.get("rss_peak_mb") for s in sys_]),
            "replay_present": (replay[0].get("present") if replay and replay[0] else None),
            "replay_canvas": (replay[0].get("canvas") if replay and replay[0] else None),
            "rows": stats([d.get("rows") for d in dom]),
        }
    return out


def fmt(s):
    return "-" if s is None else f"{s['median']:.0f}"


def fmt90(s):
    return "-" if s is None else f"{s['p90']:.0f}"


def fmt_sd(s):
    return "-" if s is None else f"{s['sd']:.0f}"


def print_variant_table(label, summ, variants, scenarios, browsers):
    print(f"\n=== {label} ===")
    print(f"{'scenario':12} {'browser':7} {'var':3} {'nav':>6} {'fp':>6} {'il':>6} "
          f"{'idle':>6} {'inter':>6} {'whole':>6} {'cpu95':>6} {'rss':>6} {'n':>2}")
    for s in scenarios:
        for b in browsers:
            for v in variants:
                k = (b, v, s)
                if k not in summ:
                    continue
                r = summ[k]
                print(f"{s:12} {b:7} {v:3} {fmt(r['nav_max']):>6} {fmt(r['fp_max']):>6} "
                      f"{fmt(r['initial_load_max']):>6} {fmt(r['idle_max']):>6} "
                      f"{fmt(r['interaction_max']):>6} {fmt(r['whole_max']):>6} "
                      f"{fmt(r['cpu_p95']):>6} {fmt(r['rss_peak_mb']):>6} {r['n']:>2}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True, help="dir containing per-variant out dirs")
    ap.add_argument("--variants", default="A,B,C,B2,C2,G2,C2G2")
    ap.add_argument("--scenarios", default="open,idle10s,scroll_down,resize")
    a = ap.parse_args()
    variants = a.variants.split(",")
    scenarios = a.scenarios.split(",")
    browsers = ["firefox", "edge"]

    runs = []
    for v in variants:
        d = os.path.join(a.root, v)
        runs.extend(load_runs(d))
    print(f"loaded {len(runs)} runs from {a.root}")

    summ = summarize(group(runs))
    print_variant_table("Phase-split medians (per variant)", summ, variants, scenarios, browsers)

    # A->X delta view for the headline metrics.
    print("\n=== A->X delta (median ms, X minus A) ===")
    print(f"{'scenario':12} {'browser':7} {'var':3} {'nav':>6} {'fp':>6} {'il':>6} "
          f"{'idle':>6} {'inter':>6} {'whole':>6}")
    for s in scenarios:
        for b in browsers:
            base = summ.get((b, "A", s))
            if not base:
                continue
            for v in variants:
                if v == "A":
                    continue
                r = summ.get((b, v, s))
                if not r:
                    continue
                d = lambda x, y: (round(x - y, 1) if (x is not None and y is not None) else None)  # noqa: E731
                nv = d(fmt_num(r['nav_max']), fmt_num(base['nav_max']))
                fp = d(fmt_num(r['fp_max']), fmt_num(base['fp_max']))
                il = d(fmt_num(r['initial_load_max']), fmt_num(base['initial_load_max']))
                idl = d(fmt_num(r['idle_max']), fmt_num(base['idle_max']))
                itr = d(fmt_num(r['interaction_max']), fmt_num(base['interaction_max']))
                wh = d(fmt_num(r['whole_max']), fmt_num(base['whole_max']))
                print(f"{s:12} {b:7} {v:3} {fmt_d(nv):>6} {fmt_d(fp):>6} {fmt_d(il):>6} "
                      f"{fmt_d(idl):>6} {fmt_d(itr):>6} {fmt_d(wh):>6}")

    # Layout-isolation view: paint-only (B/C, visibility:hidden) vs layout-removal
    # (B2/C2, display:none). The KEY question the previous run could not answer.
    print("\n=== LAYOUT ISOLATION: paint-only (B/C) vs layout-removed (B2/C2) ===")
    print("    (median ms; a drop only in B2/C2 that B/C lack = LAYOUT cost)")
    print(f"{'scenario':12} {'browser':7} {'A':>6} {'B(vis)':>7} {'B2(none)':>8} "
          f"{'C(vis)':>7} {'C2(none)':>8} {'C2G2':>6}")
    for s in scenarios:
        for b in browsers:
            def m(v, k):
                r = summ.get((b, v, s))
                return fmt(r[k]) if r else "-"
            print(f"{s:12} {b:7} {m('A','nav_max'):>6} {m('B','nav_max'):>7} {m('B2','nav_max'):>8} "
                  f"{m('C','nav_max'):>7} {m('C2','nav_max'):>8} {m('C2G2','nav_max'):>6}")
    print("\n  (idle_max variant of the same table)")
    print(f"{'scenario':12} {'browser':7} {'A':>6} {'B(vis)':>7} {'B2(none)':>8} "
          f"{'C(vis)':>7} {'C2(none)':>8} {'C2G2':>6}")
    for s in scenarios:
        for b in browsers:
            def m2(v, k):
                r = summ.get((b, v, s))
                return fmt(r[k]) if r else "-"
            print(f"{s:12} {b:7} {m2('A','idle_max'):>6} {m2('B','idle_max'):>7} {m2('B2','idle_max'):>8} "
                  f"{m2('C','idle_max'):>7} {m2('C2','idle_max'):>8} {m2('C2G2','idle_max'):>6}")

    # Per-rep raw values for the headline cells (stability check).
    print("\n=== per-rep raw values (open) ===")
    for b in browsers:
        for v in variants:
            r = summ.get((b, v, "open"))
            if not r:
                continue
            nav = r.get("nav_max") or {}
            idle = r.get("idle_max") or {}
            print(f"  {b} {v}: nav n={nav.get('n')} med={fmt(nav)} min={nav.get('min')} "
                  f"max={nav.get('max')} sd={nav.get('sd')} | idle med={fmt(idle)} "
                  f"min={idle.get('min')} max={idle.get('max')} sd={idle.get('sd')}")


def fmt_num(s):
    return s["median"] if s else None


def fmt_d(x):
    return "-" if x is None else f"{x:+.0f}"


if __name__ == "__main__":
    main()

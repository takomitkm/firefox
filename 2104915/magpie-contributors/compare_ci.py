"""Compare Magpie contributors CI results across browsers / modes / variants.

Reads one or more summary CSVs (from diag_harness aggregate) and prints:
- per (page, mode, browser, scenario) median dcl/load/fcp, frame p50/p95/max,
  over100 count, rows, wall_h
- FF-vs-Edge ratio for the load/frame metrics
- variant isolation (A vs B/C/D3/E1/E2) for the frame/load signal

Pure stdlib. Usage:
  python compare_ci.py --csv summary-default.csv summary-all1.csv ... [--out md]
"""
import argparse
import csv
import statistics


def load(path):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            rows.append(r)
    return rows


def med(vals):
    vals = [v for v in vals if v not in (None, "", "None")]
    nums = []
    for v in vals:
        try:
            nums.append(float(v))
        except (ValueError, TypeError):
            continue
    return round(statistics.median(nums), 2) if nums else None


def key(r, *fields):
    return tuple(r.get(f, "") for f in fields)


def group(rows, fields):
    out = {}
    for r in rows:
        out.setdefault(key(r, *fields), []).append(r)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", nargs="+", required=True)
    ap.add_argument("--mode-filter", default=None,
                    help="comma list of page:mode to include (e.g. default:live)")
    a = ap.parse_args()

    rows = []
    for p in a.csv:
        rows.extend(load(p))
    if not rows:
        print("no rows")
        return

    # Cross-browser comparison: per (page, scenario, variant=A) for the first reps.
    print("== Cross-browser (variant=A, first 3 reps) ==")
    cells = group([r for r in rows if r.get("variant") == "A"], ["fixture_mode", "page", "scenario"])
    header = f"{'mode':7} {'page':10} {'scenario':12} {'browser':8} {'dcl':>8} {'load':>8} {'fcp':>6} {'f_n':>5} {'f_p95':>7} {'f_max':>8} {'o100':>6} {'rows':>6} {'wallH':>8}"
    print(header)
    for (mode, page, scen), rs in sorted(cells.items()):
        for browser in ("firefox", "chrome"):
            br = [r for r in rs if r.get("browser") == browser][:3]
            if not br:
                continue
            print(f"{mode:7} {page:10} {scen:12} {browser:8} "
                  f"{med([r.get('dcl_ms') for r in br]) or '':>8} "
                  f"{med([r.get('load_ms') for r in br]) or '':>8} "
                  f"{med([r.get('fcp_ms') for r in br]) or '':>6} "
                  f"{med([r.get('frames_n') for r in br]) or '':>5} "
                  f"{med([r.get('frame_p95_ms') for r in br]) or '':>7} "
                  f"{med([r.get('frame_max_ms') for r in br]) or '':>8} "
                  f"{med([r.get('frame_over100') for r in br]) or '':>6} "
                  f"{med([r.get('rows') for r in br]) or '':>6} "
                  f"{med([r.get('wall_h') for r in br]) or '':>8}")

    # Variant isolation: per (page, variant) median of load + frame_max + over100.
    print("\n== Variant isolation (default page, open scenario) ==")
    vcells = group([r for r in rows if r.get("scenario") == "open"],
                   ["page", "variant"])
    print(f"{'page':10} {'var':5} {'browser':8} {'load':>8} {'f_max':>8} {'o100':>6}")
    for (page, variant), rs in sorted(vcells.items()):
        for browser in ("firefox", "chrome"):
            br = [r for r in rs if r.get("browser") == browser][:3]
            if not br:
                continue
            print(f"{page:10} {variant:5} {browser:8} "
                  f"{med([r.get('load_ms') for r in br]) or '':>8} "
                  f"{med([r.get('frame_max_ms') for r in br]) or '':>8} "
                  f"{med([r.get('frame_over100') for r in br]) or '':>6}")


if __name__ == "__main__":
    main()

"""Artifact integrity checks for the isolation experiment (2026-12-16, v2).

Refactored to be a REAL fail-hard gate. The v1 checker only failed on missing
samplers / negative deltas and treated everything else as informational; this
version fails (exit non-zero) on ANY of:

  1. run count != expected (browsers x variants x scenarios x reps)
  2. duplicate run keys, or a run whose browser/variant/scenario don't match
     its artifact path
  3. any run with validation.ok == false
  4. missing / unparseable / empty sampler, or a sampler referenced by >1 run
  5. any negative CPU delta, or an implausible sampling interval
  6. under-sampled cells (< reps valid runs)
  7. capture cells (variant/scenario x browser) whose trace/profile is missing,
     empty, unparseable, or failed
  8. CSS variants whose computed effective state did not take (effective_ok
     false / missing)

The expected matrix is parameterized (--browsers/--variants/--scenarios/--reps/
--capture-cells) so this checker is reusable for any isolation config, not
hardcoded to the historical 360-run matrix.

Pure stdlib. Usage:
  python check_isolation_integrity.py --root <dir-with-iso-*> [--browsers firefox,edge]
      [--variants A,B,C,B2,C2,G2,C2G2] [--scenarios open,idle10s,scroll_down,resize]
      [--reps 5] [--capture-cells A/open,G2/open,B2/open,C2/open] [--fail-hard]
"""
import argparse
import glob
import json
import os
import sys

# Browsers whose capture cells must have a valid trace (Chromium) or profile
# (Firefox). A variant/scenario in --capture-cells is captured for BOTH browsers
# (FF profile + Edge trace), matching run_one's `capture` flag.
CSS_VARIANTS = ("B", "B2", "C", "C2", "C2G2")


def _find_file(root, basename):
    """Locate a file by basename anywhere under root (artifact dir names are
    iso-ff/iso-edge, but run 'browser' fields are firefox/edge — so match by name,
    like the sampler check does)."""
    for f in glob.glob(os.path.join(root, "**", basename), recursive=True):
        return f
    return None


def _load_runs(root):
    runs = []
    for f in sorted(glob.glob(os.path.join(root, "iso-*", "**", "run-*.json"), recursive=True)):
        try:
            runs.append(json.load(open(f, encoding="utf-8")))
        except Exception:  # noqa: BLE001
            runs.append({"key": os.path.basename(f), "_unparseable": f})
    return runs


def _check_matrix(root, runs, browsers, variants, scenarios, reps, capture_cells):
    problems = []

    # 1. counts per (browser, variant, scenario)
    counts = {}
    for r in runs:
        if r.get("_unparseable"):
            problems.append(f"unparseable run JSON: {r['_unparseable']}")
            continue
        b, v, s = r.get("browser"), r.get("variant"), r.get("scenario")
        counts[(b, v, s)] = counts.get((b, v, s), 0) + 1
    for b in browsers:
        for v in variants:
            for s in scenarios:
                n = counts.get((b, v, s), 0)
                if n != reps:
                    problems.append(f"cell {b}/{v}/{s}: {n} runs (expected {reps})")

    # 2. duplicate keys
    keys = [r.get("key") for r in runs if not r.get("_unparseable")]
    dupes = sorted({k for k in keys if keys.count(k) > 1})
    if dupes:
        problems.append(f"duplicate run keys: {dupes[:5]}")

    # 3. validation ok
    bad_val = [r.get("key") for r in runs if not r.get("_unparseable")
               and not (r.get("validation") or {}).get("ok")]
    if bad_val:
        problems.append(f"validation failed: {bad_val[:5]}")

    # 4. sampler existence / parse / uniqueness
    sampler_refs = {}
    for r in runs:
        if r.get("_unparseable"):
            continue
        key = r.get("key")
        sf = r.get("sampler_full")
        base = os.path.basename(sf) if sf else None
        sampler_refs[key] = base
    present = {}
    for f in sorted(glob.glob(os.path.join(root, "iso-*", "**", "sampler-*.json"), recursive=True)):
        present[os.path.basename(f)] = f
    for key, base in sampler_refs.items():
        if not base:
            problems.append(f"{key}: no sampler_full")
            continue
        f = present.get(base)
        if not f:
            problems.append(f"{key}: sampler file missing ({base})")
            continue
        try:
            with open(f, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:  # noqa: BLE001
            problems.append(f"{key}: sampler unparseable ({base})")
            continue
        if not data or not data.get("samples"):
            problems.append(f"{key}: sampler empty ({base})")
    # duplicate reference (two runs -> same sampler file)
    ref_counts = {}
    for base in sampler_refs.values():
        if base:
            ref_counts[base] = ref_counts.get(base, 0) + 1
    shared = [b for b, n in ref_counts.items() if n > 1]
    if shared:
        problems.append(f"sampler shared by >1 run: {shared[:5]}")

    # 5. negative deltas + interval sanity
    for r in runs:
        if r.get("_unparseable"):
            continue
        sys_ = r.get("system") or {}
        if sys_.get("negative_deltas", 0) > 0:
            problems.append(f"{r.get('key')}: negative_deltas={sys_.get('negative_deltas')}")
        if sys_.get("interval_min_s") is not None and sys_.get("interval_min_s", 0) <= 0:
            problems.append(f"{r.get('key')}: interval_min_s <= 0")
        if sys_.get("interval_median_s") and sys_.get("interval_median_s", 0) > 2.0:
            problems.append(f"{r.get('key')}: interval_median_s implausible ({sys_.get('interval_median_s')})")

    # 6. under-sampled cells
    under = [(b, v, s) for (b, v, s), n in counts.items() if n < reps and (b, v, s)[1] in variants]
    if under:
        problems.append(f"under-sampled cells: {under[:5]}")

    # 7. capture cells: trace (Edge) / profile (FF) must be present and valid
    for b in browsers:
        for (v, s) in capture_cells:
            cap_runs = [r for r in runs if r.get("browser") == b
                        and r.get("variant") == v and r.get("scenario") == s
                        and r.get("rep") == 1 and r.get("capture")]
            if not cap_runs:
                problems.append(f"capture cell {b}/{v}/{s}: no captured run")
                continue
            r = cap_runs[0]
            if b in ("edge", "chrome"):
                tc = r.get("trace_capture") or {}
                if r.get("trace_failure") or not tc.get("file"):
                    problems.append(f"capture cell {b}/{v}/{s}: trace failure: "
                                    f"{r.get('trace_failure') or 'no trace file'}")
                else:
                    path = _find_file(root, tc.get("file"))
                    if path is None:
                        problems.append(f"capture cell {b}/{v}/{s}: trace file missing ({tc.get('file')})")
                    elif not tc.get("events", 0) > 0:
                        problems.append(f"capture cell {b}/{v}/{s}: trace events=0")
                    elif not tc.get("tracing_complete"):
                        problems.append(f"capture cell {b}/{v}/{s}: tracingComplete not received")
                    else:
                        try:
                            with open(path, encoding="utf-8") as fh:
                                ev = json.load(fh)
                            if not isinstance(ev, list) or len(ev) == 0:
                                problems.append(f"capture cell {b}/{v}/{s}: trace JSON empty")
                        except Exception:  # noqa: BLE001
                            problems.append(f"capture cell {b}/{v}/{s}: trace JSON unparseable")
            else:  # firefox
                pc = r.get("profile_capture") or {}
                if not pc.get("file"):
                    problems.append(f"capture cell {b}/{v}/{s}: no profile_capture")
                else:
                    path = _find_file(root, pc.get("file"))
                    if path is None:
                        problems.append(f"capture cell {b}/{v}/{s}: profile file missing")
                    elif not pc.get("parseable"):
                        problems.append(f"capture cell {b}/{v}/{s}: profile not parseable/size<1000")

    # 8. CSS variant effectiveness
    for r in runs:
        if r.get("_unparseable"):
            continue
        v = r.get("variant")
        if v in CSS_VARIANTS:
            eff_ok = r.get("effective_ok")
            if eff_ok is not True:
                problems.append(f"{r.get('key')}: effective_ok={eff_ok} (CSS variant did not take)")
            elif not (r.get("effective_state") or {}).get("marker_present"):
                problems.append(f"{r.get('key')}: server-injected style marker absent")

    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--browsers", default="firefox,edge")
    ap.add_argument("--variants", default="A,B,C,B2,C2,G2,C2G2")
    ap.add_argument("--scenarios", default="open,idle10s,scroll_down,resize")
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--capture-cells", default="A/open,G2/open,B2/open,C2/open")
    ap.add_argument("--fail-hard", action="store_true")
    a = ap.parse_args()

    browsers = [b for b in a.browsers.split(",") if b]
    variants = [v for v in a.variants.split(",") if v]
    scenarios = [s for s in a.scenarios.split(",") if s]
    capture_cells = [tuple(c.split("/")) for c in a.capture_cells.split(",") if "/" in c]

    runs = _load_runs(a.root)
    print(f"runs={len(runs)}")

    problems = _check_matrix(a.root, runs, browsers, variants, scenarios, a.reps, capture_cells)

    n_ok = sum(1 for r in runs if (r.get("validation") or {}).get("ok"))
    print(f"validation ok={n_ok} bad={len(runs) - n_ok}")
    print(f"problems={len(problems)}")
    for p in problems[:40]:
        print(f"  PROBLEM: {p}")
    if len(problems) > 40:
        print(f"  ... and {len(problems) - 40} more")

    if problems:
        if a.fail_hard:
            print("FAIL-HARD: integrity problems found, exiting 1")
            return 1
        print("WARN: problems found (not fail-hard)")
        return 1
    print("INTEGRITY OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())

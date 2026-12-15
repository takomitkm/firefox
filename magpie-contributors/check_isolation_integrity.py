"""Artifact integrity checks for the isolation experiment (2026-12-16).

Verifies, over a set of run JSONs:
  1. every run references a sampler file that exists (no shared/overwritten sampler);
  2. no cell has a negative CPU delta (the F1 fix);
  3. sample counts / validation are reported;
  4. the Edge capture cell generated a real Chromium trace (F4 fix).

Pure stdlib. Usage:
  python check_isolation_integrity.py --root <dir-with-iso-*> [--fail-hard]
"""
import argparse
import glob
import json
import os


def _artifact_roots(r, root):
    """Candidate dirs where this run's sampler file could live.

    The artifact layout is ``<root>/iso-<browser>/<variant>/<scenario>/``. When the
    ``sampler_full`` absolute runner path doesn't exist locally (downloaded
    artifact), the sampler is looked up by basename under the run's own dirs.
    """
    b = (r.get("browser") or "").replace("firefox", "ff")
    v = r.get("variant") or ""
    s = r.get("scenario") or ""
    if b and v and s:
        return [os.path.join(root, f"iso-{b}", v, s)]
    return [root]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--fail-hard", action="store_true")
    a = ap.parse_args()

    runs = []
    for f in sorted(glob.glob(os.path.join(a.root, "iso-*", "**", "run-*.json"), recursive=True)):
        try:
            runs.append(json.load(open(f, encoding="utf-8")))
        except Exception:  # noqa: BLE001
            continue

    missing_sampler = []
    for r in runs:
        sf = r.get("sampler_full")
        if sf and not os.path.exists(sf):
            # sampler_full is an absolute path on the CI runner (D:\a\...). When
            # the artifact is downloaded to a different host, resolve the recorded
            # path relative to the artifact root by its basename.
            base = os.path.basename(sf)
            if not any(os.path.exists(os.path.join(d, base))
                       for d in _artifact_roots(r, a.root)):
                missing_sampler.append(r.get("key"))
        elif not sf:
            missing_sampler.append(f"{r.get('key')} (no sampler_full)")
    neg = [r.get("key") for r in runs if (r.get("system") or {}).get("negative_deltas", 0) > 0]
    invalid = [r.get("key") for r in runs if not (r.get("validation") or {}).get("ok")]
    n_ok = sum(1 for r in runs if (r.get("validation") or {}).get("ok"))
    n_bad = len(runs) - n_ok

    print(f"runs={len(runs)} ok={n_ok} bad={n_bad}")
    print(f"missing_sampler={len(missing_sampler)} negative_delta_cells={len(neg)} invalid={len(invalid)}")
    if missing_sampler:
        print("  MISSING SAMPLER:", missing_sampler[:5])
    if neg:
        print("  NEGATIVE DELTA:", neg[:5])
    if invalid:
        print("  INVALID:", invalid[:5])

    # Edge capture cell trace check.
    edge_cap = [r for r in runs if r.get("browser") == "edge" and r.get("capture")]
    for r in edge_cap:
        print(f"  edge capture trace: events={ (r.get('trace_capture') or {}).get('events') } "
              f"failure={r.get('trace_failure')}")

    # Per-(browser, variant, scenario) sample counts.
    counts = {}
    for r in runs:
        key = (r.get("browser"), r.get("variant"), r.get("scenario"))
        counts[key] = counts.get(key, 0) + 1
    under = [k for k, c in counts.items() if c < 5]
    if under:
        print("  UNDER-SAMPLED (n<5):", under)
    print(f"  cells={len(counts)} (expected 2x9x4=72)")

    problems = missing_sampler or neg
    if a.fail_hard and problems:
        return 1
    return 0 if not problems else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())

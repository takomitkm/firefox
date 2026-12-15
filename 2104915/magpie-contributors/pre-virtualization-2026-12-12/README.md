# Pre-virtualization Magpie Contributors fixture — 2026-12-12 reconstruction

This directory reconstructs the **historical pre-virtualization** Magpie
Contributors page (the shape deployed on 2026-12-12, the day of the reported
freeze) and compares it against the post-virtualization page.

## Why

The bug-report freeze was observed on the pre-refactor page. The post-refactor
page virtualizes the wall, so the current frozen-fixture (which measures the
post-refactor shape) cannot directly reproduce what the reporter saw. To
attribute the freeze correctly, we rebuilt the exact pre-refactor page and
measured it under the same harness.

## What is here

| File | Contents |
|---|---|
| `fixture/` | Historical pre-virtualization page (3150-row full wall, no virtualizer) + assets + `contributors/replay.json` |
| `fixture-manifest.json` | Provenance (source repo/commit/method) + SHA-256 of every file |
| `phase1-version-identification.md` | Phase 1: identified Dec-12 version as `6f4848f0c5` (byte-identical to refactor parent `4aa95364d7`) |
| `assemble_fixture.py` | Reconstruction script (shell + `credits-cli wall` fragment), stdlib-only |
| `probe_load.py` | Local smoke probe (serve fixture + Edge headless load) |
| `comparison-report.md` | Phase 6: historical vs current freeze comparison + conclusion |
| `harness-changes-audit.md` | Audit of the `--fixture-dir` harness changes + 3 defects found/fixed |
| `historical-edge-summary.csv` | Historical Edge matrix aggregate (27 runs) |
| `historical-firefox-summary.csv` | Historical Firefox matrix aggregate (27 runs) |
| `current-all1-summary.csv` | Post-virtualization full-table (`?all=1`) CI matrix aggregate (90 runs) |
| `current-default-summary.csv` | Post-virtualization virtualized default CI matrix aggregate (90 runs) |
| `compare_historical_vs_current.py` | Comparison analysis script |

## Headline conclusion

The freeze is **not Firefox-specific**: the historical 3150-row wall freezes both
Firefox 162 (worst frame 126–888 ms) and Edge 159 (374–1432 ms) at first paint.
The virtualization refactor fixed the **default** view (2–3 mounted rows → worst
~120 ms, many scenarios zero frames >100 ms), but the full-table `?all=1` page
still freezes both browsers — confounded by +12.5% wall growth (3150→3545 rows).

See `comparison-report.md` for the full tables and caveats.

## Reproduce

```bash
# Serve the historical fixture (harness --fixture-dir)
python magpie-contributors/diag_harness.py run --browser firefox --page default \
    --profile fresh --scenario open --variant A --rep 1 --outdir out \
    --port 8801 --fixture-dir <this-dir>/fixture

# Full historical matrix (Firefox or Edge)
python magpie-contributors/diag_harness.py matrix --browser firefox --page default \
    --profile fresh --reps 3 --outdir out --port 8802 \
    --fixture-dir <this-dir>/fixture

# Compare historical vs current
python compare_historical_vs_current.py --hist <hist-out> \
    --cur-all1 <ci-all1-out> --cur-default <ci-default-out>
```

## Caveats (bounding the comparison)

1. **Reconstruction, not confirmed deployment.** No deployment workflow / Wayback
   snapshot exists; the page is served from committed `site/public`. The
   reconstruction uses the refactor parent (byte-identical to Dec-12 HEAD).
2. **Row growth confound.** Historical 3150 vs current all1 3545 (+12.5% in 3 days).
3. **Local vs CI environment.** dcl/load/fcp absolutes not directly comparable;
   frame metrics are the valid cross-browser signal.
4. **Firefox longtask unsupported** in headless (`lt_supported_by_browser=False`);
   frame metric is the valid proxy.
5. **API-derived fields excluded** (issue authors / X accounts / Discord joins not
   reproducible as-of Dec-12 without a GH token); deterministic git-derived core.

# Pre-virtualization Magpie Contributors fixture — 2026-12-12 reconstruction

This directory documents the **historical pre-virtualization** Magpie
Contributors page (the shape deployed on 2026-12-12, the day of the reported
freeze) and compares it against the post-virtualization page.

## Why

The bug-report freeze was observed on the pre-refactor page. The post-refactor
page virtualizes the wall, so the current frozen-fixture (which measures the
post-refactor shape) cannot directly reproduce what the reporter saw. To
attribute the freeze correctly, we rebuilt the exact pre-refactor page and
measured it under the same harness.

## Source (corrected 2026-12-15)

The historical fixture is built from **`yetone/magpie@6f4848f0c5`** — the
**actual Dec-12 main HEAD** (2026-12-12 21:40:42 +0800). The earlier draft used
the refactor parent `4aa95364d7`, which is **213 commits later (Dec-14)** — wrong
for Dec-12. Although the page *files* are byte-identical, the generated wall is
not: the corrected Dec-12 wall has **2688 rows / 68 parts** (the `4aa95364`
reconstruction gave 3150 rows). The `4aa95364` reconstruction is preserved as a
separate documented reference (superseded for the comparison).

The corrected fixture lives in the repo at `magpie-contributors/fixture-dec12/`
(served by the harness via `--fixture-dir`); the generation inputs are recorded
in `fixture-manifest.json` and `SHA256SUMS.json`.

## What is here

| File | Contents |
|---|---|
| `fixture/` | **Superseded reference** — the earlier `4aa95364d7` reconstruction (3150-row wall, page-files byte-identical but generated-wall content from Dec-14). Kept as a documented reference; NOT the comparison source. |
| `fixture-manifest.json` | Provenance for the `fixture/` (4aa95364) reconstruction |
| `phase1-version-identification.md` | Phase 1: identified Dec-12 version as `6f4848f0c5` (corrected source; documents why `4aa95364` is wrong) |
| `assemble_fixture.py` | Parameterized reconstruction script (CLI `--src/--scratch/--out/--source-commit`), stdlib-only, no hardcoded paths |
| `probe_load.py` | Local smoke probe (serve a fixture dir + headless load, `--fixture-dir`/`--browser`/`--binary-path`) |
| `comparison-report.md` | Phase 6: historical vs current freeze comparison + conclusion (controlled-CI run 49529047648, tables filled) |
| `harness-changes-audit.md` | Audit of the `--fixture-dir` harness changes + 3 defects + 2026-12-15 correctness upgrade |
| `compare_historical_vs_current.py` | Comparison analysis script (firefox+edge, per-phase max) |
| `historical-edge-summary.csv` / `historical-firefox-summary.csv` | **Superseded** local historical aggregates (wrong source; replaced by the controlled-CI run) |
| `current-all1-summary.csv` / `current-default-summary.csv` | Post-virtualization CI aggregates (kept; the controlled-CI run refreshes these) |

## Headline conclusion

The freeze is **not Firefox-specific**: the historical 2688-row wall is a
large-DOM cost that both Firefox 162 and Edge pay — Firefox at first paint
(`fp_max` 95–171 ms, 8/9 scenarios >100 ms), Edge during interaction/scroll phases
(`fp_max` 56–60 ms but whole-scenario `f_max` 446–1452 ms). The virtualization
refactor fixed the **default** view (2–3 mounted rows, `fp_max` <100 ms both
engines), but the full-table `?all=1` page still freezes both browsers — confounded
by wall growth (2688→3545 rows, +31.9%).

See `comparison-report.md` for the full tables and caveats (controlled-CI run
49529047648).

## Reproduce

```bash
# Serve the historical fixture (harness --fixture-dir)
python magpie-contributors/diag_harness.py run --browser firefox --page default \
    --profile fresh --scenario open --variant A --rep 1 --outdir out \
    --port 8801 --binary-path "<firefox.exe>" --fixture-dir <repo>/magpie-contributors/fixture-dec12

# Full historical matrix (Firefox or Edge)
python magpie-contributors/diag_harness.py matrix --browser firefox --page default \
    --profile fresh --reps 3 --outdir out --port 8802 \
    --binary-path "<firefox.exe>" --fixture-dir <repo>/magpie-contributors/fixture-dec12

# Compare historical vs current (after the controlled-CI run)
python compare_historical_vs_current.py --hist <hist-out> \
    --cur-all1 <ci-all1-out> --cur-default <ci-default-out>
```

## Caveats (bounding the comparison)

1. **Reconstruction, not confirmed deployment.** No deployment workflow / Wayback
   snapshot exists; the page is served from committed `site/public`. The
   reconstruction uses the actual Dec-12 HEAD `6f4848f0c5`.
2. **Row growth confound.** Historical 2688 vs current all1 3545 (+31.9% in 3 days).
3. **Controlled CI environment.** Historical and current run in the same CI
   environment with the same Firefox/Edge binaries; frame metrics are directly
   comparable (the earlier local-vs-CI comparison was not controlled).
4. **Firefox longtask unsupported** in headless (`lt_supported_by_browser=False`);
   frame metric is the valid proxy.
5. **API-derived fields excluded** (issue authors / X accounts / Discord joins /
   commit-address logins are refused by the cutoff preload — not reproducible
   as-of Dec-12 without a GH token); deterministic git-derived + Dec-12-pinned
   plugins/npm/dist core.

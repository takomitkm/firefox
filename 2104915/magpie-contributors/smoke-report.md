# Magpie Contributors Smoke Report

8-run acceptance smoke on this machine (Firefox 162 + Chrome), run with
`python diag_harness.py smoke --outdir out --port 8822`. Results:
`smoke-results.csv` (same directory).

> **Browser identity note:** this early smoke ran **Chrome** (the old smoke cells
> used `browser=chrome` and `launch_chrome` launched Chrome). The browser-identity
> correctness upgrade (2026-12-15) makes the browser explicit and never silently
> substitutes; the current smoke uses `edge` cells (the Blink control the matrix
> actually runs). The `chrome` rows below are from the earlier run and are kept as
> the record of what ran then.

## Acceptance criteria verified

| Criterion | Result |
|---|---|
| 8 runs (FF+Chrome × default/all1 × open × 2), alternating browser | 8/8 ran |
| Every run `ok=true` (page loaded, instrumentation present, rAF>0) | 8/8 ok |
| No cell failures | 0 |
| Both browsers launch headless | FF 162.0 (BiDi), Chrome 159.0.4402.55 (CDP) |
| DOM shape correct per page | default → 2-5 rows (virtualized), all1 → 3545 rows |
| Long-Task supported distinction | Edge `true`, FF `false` (no `longtask` entryType) |
| Instrumentation preload present | 8/8 `preload=true` |

## Per-cell results

| browser | page | rep | ok | wall_s | dcl_ms | rows | lt_status | lt_supported_by_browser |
|---|---|---|---|---|---|---|---|---|
| chrome | all1 | 1 | ✓ | 5.03 | 1137 | 3545 | supported | true |
| chrome | all1 | 2 | ✓ | 5.09 | 1214 | 3545 | supported | true |
| chrome | default | 1 | ✓ | 3.79 | 441 | 2 | supported | true |
| chrome | default | 2 | ✓ | 4.21 | 853 | 2 | supported-zero | true |
| firefox | all1 | 1 | ✓ | 8.83 | 1230 | 3545 | supported-zero | false |
| firefox | all1 | 2 | ✓ | 8.75 | 964 | 3545 | supported-zero | false |
| firefox | default | 1 | ✓ | 9.20 | 989 | 5 | supported-zero | false |
| firefox | default | 2 | ✓ | 8.68 | 703 | 3 | supported-zero | false |

## Observations

- **Firefox is slower to start** (wall_s 8.7-9.2 s vs Chrome 3.8-5.1 s) — the
  BiDi session + profiler env setup dominate; this is harness/startup, not the
  page. `dcl_ms` is the page-load signal and is comparable across browsers for
  the same page (Chrome default 441/853, FF default 703/989).
- **`rows` is scenario/page dependent**: default virtualizes to 2-5 mounted rows;
  all1 renders the full 3545-row table. The smoke only measures `open`, so 2-5
  (default) and 3545 (all1) are the expected values.
- **Long-Task**: Chrome reports `supported` (real longtask entries); Firefox
  reports `supported-zero` (API present but no `longtask` entryType listed, so
  `frames.max_ms` is the proxy). This is the documented FF limitation, not a
  measurement failure.
- **Frame over100**: Chrome default shows 2 long frames (223.8/204.7 ms) on the
  first paint; FF default shows 1 (213 ms). all1 shows more (FF 167/179, Chrome
  523.8/507) — the full-table render does have multi-hundred-ms frames in both
  browsers, but the harness records these; the CI matrix will give the rep-median
  comparison.

## What the smoke does NOT cover

- Only `open` scenario (no refresh/scroll/idle/resize/tab_switch/back_forward).
- Only fresh profile, variant A, live mode.
- No capture (profiler/trace) — that's exercised in the full matrix.

The full 9-scenario × 5-rep matrix (default+all1 × live/static) and the variant
matrix (A/B/C/D3/E1/E2) are the CI job; see `ci-analysis.md` once it completes.

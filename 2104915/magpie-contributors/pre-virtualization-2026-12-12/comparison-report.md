# Phase 6 — Historical vs current: freeze comparison and conclusion

This report compares the **historical pre-virtualization** Magpie Contributors page
against the **post-virtualization** page, using the frozen-fixture diagnostic
harness — **all measured in controlled CI environments** (same Firefox 162 + Edge
binary, same GitHub-hosted Windows runner, same harness).

**Source correction (2026-12-15)**: the historical fixture is built from
**`yetone/magpie@6f4848f0c5`** — the **actual Dec-12 main HEAD** (2026-12-12
21:40:42 +0800), **not** the refactor parent `4aa95364d7`. `4aa95364d7` is 213
commits later (Dec-14). The corrected Dec-12 wall has **2688 rows / 68 parts**.
The earlier `4aa95364` reconstruction (3150 rows) is preserved as a separate
documented reference.

**Fixture status**: this is a **historical source-state reconstruction candidate**
built from `6f4848f0c5` — NOT a verified snapshot of what the production container
deployed on 2026-12-12. The page *files* at `6f4848f0c5` are byte-identical to the
refactor parent, and the wall was regenerated with the GH token cleared + plugins
pinned to the Dec-12 cutoff + API fields excluded. Whether the live container ran
exactly this commit is **not verified**; the fixture is the best reconstruction of
that source state.

## Two CI runs, not one

The numbers below are from **two** controlled-CI runs of the SAME harness and SAME
fixtures (only the docs changed between them, not the harness/workflow):

| Run | Commit | Result |
|---|---|---|
| **#16** | `94d0f42f` (2026-12-15) | all steps success |
| **#17** | `da27deab` (2026-12-15, docs-only) | all steps success |

Run-to-run spread (5 reps per cell) is reported where it matters. A claim is
called **reproducible** only when both runs agree in kind; a difference across
runs is called **single-run / not confirmed**. Medians are over 5 reps; the
per-cell spread (min–max) is the honest uncertainty.

## Headline

The historical 2688-row wall is a large-DOM cost that **both engines pay**, but
in **different phases** — and neither phase is what the earlier report claimed:

- **Firefox pays at NAVIGATION (before FCP)**, not at first paint. FF `nav_max`
  is 168–407 ms across scenarios in both runs; `fp_max` is 76–206 ms (lower).
  A `fp_max < 100 ms` claim is NOT evidence of a clean load — `nav_max` is the
  freeze. (Run #17 open: FF `nav_max` 289 ms, `fp_max` 94 ms.)
- **Edge pays at IDLE (after FCP+500 ms)**, not during scroll/interaction. Edge
  `idle_max` is 446–594 ms across scenarios in both runs; `nav_max` is 27–99 ms,
  `fp_max` is 56–75 ms. Edge's whole-scenario max IS the idle max in every
  scenario — the earlier "Edge scroll/interaction" attribution was wrong.
- **Both are reproducible** across runs #16 and #17 (FF nav 168–407 ms, Edge idle
  446–594 ms; the per-cell spreads overlap). The one exception: Edge `refresh`
  idle_max (19.8 → 385.9 ms) — **not confirmed**, single-run variation on reload.

The virtualization refactor's win is the **default view** (virtualized, 2–3
mounted rows): it is far lighter than the historical full wall, BUT it is not
fully clean — the current default still has `nav_max` >100 ms in several
scenarios (FF 106–199 ms, Edge ~118–133 ms in Run #17). So the problem is
**reduced, not eliminated**, by the refactor; the full `?all=1` table (3545 rows)
still freezes both engines.

## Method (recap)

- **Historical fixture**: reconstructed from `yetone/magpie@6f4848f0c5` (actual
  Dec-12 HEAD). `default.html` IS the full 2688-row static wall, no virtualizer
  (`data-wall` absent, `wall.js` has no `wall.json` fetch). 2,540,333 bytes.
  Generated with the GH token cleared, the plugins bare clone pinned to the
  Dec-12 cutoff commit `14333e70`, the npm registry + dist index filtered to the
  Dec-12 cutoff, and `api.github.com` refused (API-derived fields excluded).
- **Current all1 fixture**: post-refactor `?all=1` full 3545-row table.
- **Current default fixture**: post-refactor virtualized page (30 SSR rows,
  `data-wall=1`, wall.js fetches `/contributors/wall.json` → 2–3 mounted rows).
- **Measurement**: frozen-fixture HTTP server + Selenium (Firefox 162 + Edge, both
  headless, explicit `--binary-path`) + in-page rAF frame sampler (document-start,
  **phase-attributed**: `nav` before FCP, `first-paint` = FCP+500ms, `idle`) +
  PerformanceObserver longtask (where supported) + psutil process-tree RSS/CPU.
- **Scenarios**: open, refresh, idle10s, scroll_down, scroll_up, scroll_10x, resize,
  tab_switch, back_forward. 5 reps per cell in CI.

## Caveats that bound the comparison

1. **Row-count growth is a confound.** Historical = 2688 rows; current all1 = 3545 rows
   (+31.9%). The "current all1 freezes more" signal is partly the larger table, not
   the refactor. Historical and current all1 are **not** equal-size inputs.
2. **Controlled environment.** Both runs use the same runner + browser binaries;
   dcl/load/fcp and frame metrics are directly comparable across the runs.
3. **Firefox longtask is not measured.** FF headless does not expose longtask in
   `PerformanceObserver.supportedEntryTypes`; FF longtask = 0 is an unsupported-API
   artifact. The rAF **frame** metric is the cross-browser-valid freeze proxy.
4. **RSS/CPU are sampled on the runner** with psutil; reported as informational.
5. **`tab_switch` includes the switch interaction** (~1000–1900 ms, every shape) —
   an artifact of the scenario, not page cost.
6. **`fp_max` is the FCP+500ms window, NOT the full first paint** (2026-12-16
   correctness fix). The full initial-load cost is `initial_load_max = max(nav, fp)`.
   Pre-FCP frames are captured by `nav_max`, which the earlier report omitted.

## Results — phase-split frame maxima (median over 5 reps)

`nav_max` = worst frame before FCP; `fp_max` = worst frame in [FCP, FCP+500ms];
`idle_max` = worst frame after FCP+500ms (until the scenario switches phase);
`whole` = worst frame in the whole scenario. **Both runs shown.**

### Historical (pre-virtualization, 2688 rows) — Run #16

| scenario | FF nav | FF fp | FF idle | FF whole | Edge nav | Edge fp | Edge idle | Edge whole |
|---|---|---|---|---|---|---|---|---|
| open | 398 | 108 | 47 | 398 | 83.6 | 58.6 | 461.5 | 461.5 |
| refresh | 70 | 171 | 45 | 228 | 26.2 | 291.8 | 19.8 | 291.8 |
| idle10s | 217 | 108 | 46 | 217 | 70.1 | 58.1 | 447.3 | 447.3 |
| scroll_down | 184 | 117 | 42 | 410 | 77.9 | 57.4 | 447.2 | 447.2 |
| scroll_up | 266 | 126 | 51 | 266 | 70.3 | 60.0 | 456.0 | 456.0 |
| scroll_10x | 301 | 95 | 77 | 301 | 72.1 | 56.9 | 446.4 | 446.4 |
| resize | 222 | 104 | 47 | 227 | 71.3 | 57.0 | 449.1 | 449.1 |
| tab_switch | 198 | 114 | 111 | 1000 | 74.0 | 58.9 | 458.0 | 1452 |
| back_forward | 168 | 101 | 50 | 168 | 71.2 | 58.7 | 454.2 | 454.2 |

### Historical (pre-virtualization, 2688 rows) — Run #17

| scenario | FF nav | FF fp | FF idle | FF whole | Edge nav | Edge fp | Edge idle | Edge whole |
|---|---|---|---|---|---|---|---|---|
| open | 289 | 94 | 98 | 304 | 74.6 | 72.9 | 588.7 | 588.7 |
| refresh | 79 | 206 | 229 | 234 | 27.1 | 56.3 | 385.9 | 385.9 |
| idle10s | 277 | 83 | 225 | 277 | 83.9 | 73.1 | 594.2 | 594.2 |
| scroll_down | 248 | 117 | 105 | 248 | 70.0 | 75.0 | 586.5 | 586.5 |
| scroll_up | 253 | 167 | 48 | 253 | 78.5 | 75.4 | 582.4 | 582.4 |
| scroll_10x | 338 | 108 | 55 | 338 | 82.9 | 74.5 | 584.2 | 584.2 |
| resize | 369 | 84 | 53 | 401 | 71.3 | 73.8 | 582.3 | 582.3 |
| tab_switch | 351 | 96 | 59 | 1001 | 99.4 | 73.9 | 579.5 | 1781.7 |
| back_forward | 369 | 76 | 191 | 369 | 77.7 | 69.1 | 580.2 | 580.2 |

### Current all1 (post-virtualization, 3545 rows) — Run #17

| scenario | FF nav | FF fp | FF idle | FF whole | Edge nav | Edge fp | Edge idle | Edge whole |
|---|---|---|---|---|---|---|---|---|
| open | 424 | 123 | 150 | 424 | 110.9 | 104.1 | 669.6 | 669.6 |
| refresh | 84 | 233 | 245 | 320 | 30.3 | 115.5 | 467.2 | 467.2 |
| idle10s | 479 | 185 | 286 | 479 | 114.1 | 99.9 | 674.8 | 674.8 |
| scroll_down | 383 | 138 | 64 | 383 | 74.3 | 96.7 | 652.7 | 652.7 |
| scroll_up | 306 | 173 | 107 | 306 | 111.6 | 99.4 | 674.9 | 674.9 |
| scroll_10x | 247 | 138 | 48 | 380 | 107.3 | 101.1 | 671.6 | 671.6 |
| resize | 396 | 156 | 101 | 454 | 84.2 | 95.4 | 667.5 | 667.5 |
| tab_switch | 443 | 135 | 73 | 1025 | 112.6 | 102.8 | 681.4 | 1628.1 |
| back_forward | 324 | 129 | 69 | 324 | 78.6 | 99.2 | 656.8 | 656.8 |

### Current default (post-virtualization, virtualized 2–3 rows) — Run #17

| scenario | FF nav | FF fp | FF idle | FF whole | Edge nav | Edge fp | Edge idle | Edge whole |
|---|---|---|---|---|---|---|---|---|
| open | 136 | 84 | 56 | 136 | 122.9 | 61.5 | 19.5 | 122.9 |
| refresh | 63 | 81 | 40 | 81 | 64.6 | 19.6 | 19.1 | 64.6 |
| idle10s | 187 | 67 | 63 | 187 | 124.6 | 53.4 | 20.7 | 124.6 |
| scroll_down | 199 | 104 | 45 | 199 | 121.2 | 58.6 | 19.7 | 121.2 |
| scroll_up | 160 | 95 | 42 | 160 | 121.9 | 57.6 | 19.7 | 121.9 |
| scroll_10x | 110 | 81 | 40 | 121 | 121.1 | 57.4 | 19.6 | 121.1 |
| resize | 106 | 118 | 50 | 133 | 118.8 | 56.9 | 18.9 | 118.8 |
| tab_switch | 168 | 107 | 52 | 1000 | 118.8 | 68.3 | 19.7 | 993.4 |
| back_forward | 86 | 110 | 48 | 110 | 132.9 | 55.5 | 19.1 | 132.9 |

## Reproducibility (Run #16 vs #17, historical 2688 rows)

| signal | Run #16 | Run #17 | per-cell spread (Run #17) | verdict |
|---|---|---|---|---|
| FF nav_max (open) | 398 | 289 | 232–407 | **reproducible** (>100 ms) |
| FF nav_max (all scen) | 168–398 | 79–369 | — | **reproducible** (all but refresh >100) |
| Edge idle_max (open) | 461.5 | 588.7 | 579–730 | **reproducible** (>400 ms) |
| Edge idle_max (all scen) | 446–458 | 579–594 | — | **reproducible** (>400 ms) |
| Edge idle_max (refresh) | 19.8 | 385.9 | — | **not confirmed** (reload varies) |
| FF fp_max (open) | 108 | 94 | — | **reproducible but NOT the dominant** |

## Era comparison — historical full table vs current all1 full table

The full table does **not** get cheaper after the refactor. Run #17: FF nav 84–479 ms
(current all1) vs 79–369 ms (historical); Edge idle 467–682 ms (current all1) vs
386–594 ms (historical) — the current all1 is as bad or worse, confounded by the
+31.9% row growth (2688→3545). Per-row the two full-table shapes are comparable;
the refactor did not make the full table cheaper.

## Conclusion (corrected)

1. **The reported freeze is a large-DOM cost, present in both engines, in
   different phases.** The historical 2688-row wall freezes Edge *and* Firefox.
   - **Firefox at navigation** (`nav_max` 168–407 ms, before FCP) — the dominant
     FF signal, reproduced in both runs. FF `fp_max` (76–206 ms) is secondary.
   - **Edge at idle** (`idle_max` 446–594 ms, after FCP+500 ms) — the dominant
     Edge signal, reproduced in both runs. Edge `nav_max` (27–99 ms) and
     `fp_max` (56–75 ms) are clean.
   - A "Firefox-only first-paint freeze" is **not** supported. Blink freezes too,
     on a different phase. And a "Edge freezes during scroll/interaction" claim is
     **not** supported — Edge's long frames are idle-phase.
2. **The virtualization refactor reduced but did NOT eliminate the default-view
   freeze.** The virtualized default (2–3 rows) is much lighter (Edge `idle_max`
   ~19 ms vs ~590 ms historical; FF `nav_max` 86–199 ms vs 168–398 ms historical),
   but it is not clean: the current default still has `nav_max` >100 ms in several
   scenarios (FF 106–199, Edge ~118–133 ms — a fixed per-load cost).
3. **The full table remains the real freeze shape.** `?all=1` (3545 rows) still
   freezes both engines as much or more — confounded by row growth. If the site
   serves the full table, the freeze is still there.
4. **What the original reporter observed was the pre-refactor default** — the full
   2688-row table (no virtualization existed). That page froze both engines; the
   refactor's value is the virtualization of that default view.
5. **`nav_max` is essential.** Omitting it (using only `fp_max`) hid the Firefox
   navigation freeze entirely. `initial_load_max = max(nav, fp)` is the honest
   initial-load metric.

## Not yet determined

- **Edge `refresh` idle_max** (19.8 vs 385.9 ms across runs) — single-run
  variation on reload; not confirmed as a stable signal.
- **Root cause attribution** — this report shows *which phase* freezes in *which*
  engine, not *why*. That is the isolation experiment
  (`isolation-experiment.md` / `isolation-experiment-report.md`), which isolates
  the contributors DOM, CSS filters, observers, external network, and the Replay.
- **Whether the production container ran exactly `6f4848f0c5`** — the fixture is a
  source reconstruction, not a verified deployment snapshot.

## Raw results

- Run #16: controlled-CI run **49529047648** (all steps success).
- Run #17: controlled-CI run **49547548950** (all steps success).
- Both artifacts contain `out-{hist,cur}-{default,all1}/` (run JSONs + sampler
  JSONs), `summary-*.csv`, fixture manifests, `env.json`.
- Historical fixture provenance: `fixture-dec12` (source commit `6f4848f0c5`),
  verified per run via `fixture.source_sha`.
- Phase metrics in the harness were corrected 2026-12-16 (nav/fp/idle definitions,
  `initial_load_max`); Run #16/#17 used the earlier definition where `fp_max` was
  the FCP+500ms window and `nav_max` was available but not reported. The tables
  above use `nav_max`/`idle_max` from both runs (recomputed from the run JSONs).

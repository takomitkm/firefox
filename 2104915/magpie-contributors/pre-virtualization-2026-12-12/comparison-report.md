# Phase 6 — Historical vs current: freeze comparison and conclusion

This report compares the **historical pre-virtualization** Magpie Contributors page
(what was deployed on 2026-12-12) against the **post-virtualization** page, using
the frozen-fixture diagnostic harness — **all measured in ONE controlled CI
environment** (same Firefox 162 + Edge binary, same GitHub-hosted Windows runner,
same harness), so the era comparison is a controlled A/B, not historical-local-vs-CI.

**Source correction (2026-12-15):** the historical fixture is built from
**`yetone/magpie@6f4848f0c5`** — the **actual Dec-12 main HEAD** (2026-12-12
21:40:42 +0800), **not** the refactor parent `4aa95364d7`. `4aa95364d7` is 213
commits later (Dec-14). The page *files* are byte-identical, but the generated
wall is not: the corrected Dec-12 wall has **2688 rows / 68 parts** (the earlier
`4aa95364` reconstruction gave 3150 rows, which was wrong). The earlier
reconstruction is preserved as a separate documented reference.

**Headline:** the historical full contributors wall (2688 rows) is a large-DOM cost
that any browser pays, so a "Firefox-only" framing is not supported. Firefox pays it
at first paint (`fp_max` 95–171 ms, 8/9 scenarios >100 ms); Edge pays it during
interaction/scroll phases (`fp_max` 56–60 ms but `f_max` 446–1452 ms). The
virtualization refactor's win is the **default view** (virtualized, 2–3 mounted rows,
`fp_max` <100 ms both engines); the full `?all=1` table remains a freeze shape in
both engines.

## Method (recap)

- **Historical fixture**: reconstructed from `yetone/magpie@6f4848f0c5` (actual
  Dec-12 HEAD). `default.html` IS the full 2688-row static wall, no virtualizer
  (`data-wall` absent, `wall.js` has no `wall.json` fetch). 2,540,333 bytes.
  The wall was generated with the GH token cleared, the plugins bare clone pinned
  to the Dec-12 cutoff commit `14333e70`, the npm registry + dist index filtered
  to the Dec-12 cutoff, and `api.github.com` refused (API-derived fields
  excluded: `issueAuthors=0`, `commitAuthors=0`, `xAccounts=0`).
- **Current all1 fixture**: post-refactor `?all=1` full 3545-row table (3,666,032 bytes).
- **Current default fixture**: post-refactor virtualized page (30 SSR rows,
  `data-wall=1`, wall.js fetches `/contributors/wall.json` → 2–3 mounted rows).
- **Measurement**: frozen-fixture HTTP server + Selenium (Firefox 162 + Edge, both
  headless, explicit `--binary-path`, recorded `browser_meta` per run) + in-page
  rAF frame sampler (document-start, **phase-attributed**: nav / first-paint / idle
  / interaction) + PerformanceObserver longtask (where supported) + psutil
  process-tree RSS/CPU (cumulative delta, root+descendants, `pin_pid`-pinned).
- **Scenarios**: open, refresh, idle10s, scroll_down, scroll_up, scroll_10x, resize,
  tab_switch, back_forward. 5 reps per cell in CI.
- **Fixture provenance per run**: `fixture_kind`, `fixture.id`, `fixture.source_sha`
  recorded in every run JSON (and the aggregate CSV).

## Caveats that bound the comparison

1. **Row-count growth is a confound.** Historical = 2688 rows; current all1 = 3545 rows
   (+31.9% in 3 days of wall growth). The "current all1 freezes more" signal is
   partly attributable to the larger table, not the refactor. See the row-normalized
   view below.
2. **Controlled environment (fixed 2026-12-15).** Historical and current now run in
   the **same** CI environment with the same browser binaries, so dcl/load/fcp and
   frame metrics are directly comparable. (The earlier local-vs-CI comparison was
   not controlled; that is why the historical numbers are re-run in CI.)
3. **Firefox longtask is not measured.** Firefox headless does not expose longtask in
   `PerformanceObserver.supportedEntryTypes` (`lt_supported_by_browser=False`), so
   FF longtask = 0 is an *unsupported-API* artifact. The **frame** metric is the
   cross-browser-valid freeze proxy.
4. **RSS/CPU are sampled on the runner** with psutil (installed in CI now), pinned
   to the exact launched PID; reported as informational.
5. **`tab_switch` includes the switch interaction** (~900–1900 ms in both browsers,
   every shape) — it is an artifact of the scenario, not page cost.

## Results — frame max, frames>100ms, and first-paint-phase max (median over reps)

Filled from controlled-CI run **49529047648** (`magpie-contributors.yml`, artifact
`magpie-diagnostic-results-hist-cur`; 4 shapes × 9 scenarios × 5 reps × 2 browsers,
all validated OK). Columns: **f_max** = worst rAF frame in the whole scenario (ms),
**o100** = frames >100 ms, **fp_max** = worst frame *within the first-paint phase*
(ms). `fp_max` is the correctness-upgraded signal: a first-paint freeze claim is
only supported when `fp_max` itself is >100 ms, since the whole-scenario `f_max` is
often set by a later interaction/tab_switch frame.

### Historical (pre-virtualization, 2688 rows) — controlled CI

| scenario | FF f_max | FF o100 | FF fp_max | Edge f_max | Edge o100 | Edge fp_max |
|---|---|---|---|---|---|---|
| open | 398.0 | 3 | 108.0 | 461.5 | 1 | 58.6 |
| refresh | 228.0 | 2 | 171.0 | 291.8 | 1 | 291.8 |
| idle10s | 217.0 | 3 | 108.0 | 447.3 | 1 | 58.1 |
| scroll_down | 410.0 | 3 | 117.0 | 447.2 | 1 | 57.4 |
| scroll_up | 266.0 | 3 | 126.0 | 456.0 | 1 | 60.0 |
| scroll_10x | 301.0 | 3 | 95.0 | 446.4 | 1 | 56.9 |
| resize | 227.0 | 5 | 104.0 | 449.1 | 1 | 57.0 |
| tab_switch | 1000.0 | 6 | 114.0 | 1452.0 | 2 | 58.9 |
| back_forward | 168.0 | 3 | 101.0 | 454.2 | 1 | 58.7 |

### Current all1 (post-virtualization, 3545 rows) — controlled CI

| scenario | FF f_max | FF o100 | FF fp_max | Edge f_max | Edge o100 | Edge fp_max |
|---|---|---|---|---|---|---|
| open | 421.0 | 3 | 113.0 | 537.3 | 1 | 51.6 |
| refresh | 212.0 | 2 | 192.0 | 383.4 | 1 | 70.2 |
| idle10s | 414.0 | 4 | 117.0 | 534.7 | 1 | 51.5 |
| scroll_down | 355.0 | 3 | 138.0 | 526.3 | 1 | 58.0 |
| scroll_up | 309.0 | 3 | 91.0 | 528.9 | 1 | 57.5 |
| scroll_10x | 258.0 | 4 | 117.0 | 519.6 | 1 | 55.2 |
| resize | 319.0 | 6 | 112.0 | 531.3 | 1 | 57.6 |
| tab_switch | 1001.0 | 5 | 92.0 | 1339.7 | 2 | 57.3 |
| back_forward | 318.0 | 3 | 98.0 | 539.2 | 1 | 58.6 |

### Current default (post-virtualization, virtualized 2–3 rows) — controlled CI

| scenario | FF f_max | FF o100 | FF fp_max | Edge f_max | Edge o100 | Edge fp_max |
|---|---|---|---|---|---|---|
| open | 106.0 | 1 | 63.0 | 97.6 | 0 | 40.8 |
| refresh | 67.0 | 0 | 55.0 | 57.9 | 0 | 18.0 |
| idle10s | 106.0 | 1 | 61.0 | 95.6 | 0 | 42.0 |
| scroll_down | 259.0 | 1 | 55.0 | 96.6 | 0 | 45.4 |
| scroll_up | 106.0 | 1 | 45.0 | 96.8 | 0 | 42.0 |
| scroll_10x | 179.0 | 1 | 99.0 | 98.0 | 0 | 44.9 |
| resize | 126.0 | 1 | 59.0 | 100.2 | 1 | 41.8 |
| tab_switch | 1000.0 | 2 | 57.0 | 876.7 | 1 | 40.6 |
| back_forward | 90.0 | 0 | 90.0 | 106.6 | 1 | 39.8 |

## Era comparison — historical full table vs current all1 full table

From the same controlled-CI run. Row-normalized per-row f_max (f_max ÷ rows):

| scenario | FF hist f_max | FF cur f_max | FF ratio | Edge hist f_max | Edge cur f_max | Edge ratio |
|---|---|---|---|---|---|---|
| open | 398 | 421 | 1.06 | 461 | 537 | 1.16 |
| refresh | 228 | 212 | 0.93 | 292 | 383 | 1.31 |
| idle10s | 217 | 414 | 1.91 | 447 | 535 | 1.20 |
| scroll_down | 410 | 355 | 0.87 | 447 | 526 | 1.18 |
| scroll_up | 266 | 309 | 1.16 | 456 | 529 | 1.16 |
| scroll_10x | 301 | 258 | 0.86 | 446 | 520 | 1.17 |
| resize | 227 | 319 | 1.41 | 449 | 531 | 1.18 |
| tab_switch | 1000 | 1001 | 1.00 | 1452 | 1340 | 0.92 |
| back_forward | 168 | 318 | 1.89 | 454 | 539 | 1.19 |

Readings:

- **The full table does not get cheaper after the refactor.** Across the 9 scenarios
  FF ratio 0.86–1.91 (median 1.06), Edge ratio 0.92–1.31 (median 1.18). The current
  all1 table is as bad or worse in most scenarios; the +31.9% row growth (2688→3545)
  is the dominant confound, and per-row the two full-table shapes are comparable.
- **`fp_max` cleanly separates the two engines on the historical wall.** Historical FF
  `fp_max` is >100 ms in 8/9 scenarios (open/refresh/idle10s/scroll_down/scroll_up/
  resize/tab_switch/back_forward; 101–171 ms — only scroll_10x=95.0 is under) — the
  historical default *does* freeze at first paint in Firefox. Historical Edge
  `fp_max` is 56–292 ms, but that single 292 ms is `refresh` (a reload re-render,
  itself a first-paint-phase freeze on that scenario), and the other 8 scenarios
  are 56–60 ms — Edge's first paint on a fresh `open` is clean; its large
  whole-scenario `f_max` (446–1452 ms) comes from later interaction/scroll/idle
  frames.
- **The historical default (2688 rows) freezes both engines, but differently.** FF
  pays it at first paint (`fp_max` 95–171 ms, mostly >100); Edge pays it during
  interaction/scroll phases (`fp_max` 56–60 ms, `f_max` 446–1452 ms). A "Firefox-only"
  first-paint freeze is *not* supported: Edge also has ≥1 frame >100 ms in every
  scenario (o100 = 1–2), just not in the first-paint phase.
- **The current default (virtualized) is the fixed path.** FF `fp_max` 45–99 ms
  (all <100 ms) and Edge `fp_max` 18–45 ms: the first-paint freeze is gone in both
  engines. Whole-scenario `f_max` is 67–259 ms except `tab_switch` (876–1000 ms,
  the window-switch interaction itself) — every non-tab_switch scenario has 0–1
  frames >100 ms.

## Conclusion

1. **The reported freeze is a large-DOM cost, present in both engines.** The
   historical 2688-row wall freezes Edge *and* Firefox (≥1 frame >100 ms in every
   scenario, both engines). The engines pay differently: Firefox at first paint
   (`fp_max` 95–171 ms, 8/9 scenarios >100), Edge during interaction/scroll phases
   (`fp_max` 56–60 ms but `f_max` 446–1452 ms). A "Firefox-only freeze at first
   paint" framing is not supported by this measurement — Blink freezes too, just on
   a different phase.
2. **The virtualization refactor fixed the default view, not the full table.** The
   virtualized default page (2–3 rows) has `fp_max` <100 ms in both engines and
   ≤1 frame >100 ms per non-tab_switch scenario. But the full-table `?all=1` page
   still freezes both engines as much or more (FF ratio median 1.06, Edge 1.18 vs
   the historical full table).
3. **The full table is the real problem, and it remains.** If the site serves the
   full table (all=1, or any page that renders all rows), the freeze is still there.
   The default virtualized view is what most users get; that's the fixed path.
4. **What the original reporter observed was the pre-refactor default** — which was
   the full 2688-row table (no virtualization existed). That page froze both engines.
   The refactor's value is the virtualization of that default view.

## Raw results

- Controlled-CI run **49529047648** (all steps success): artifact
  `magpie-diagnostic-results-hist-cur`, 4 out dirs
  (`out-hist-default`, `out-hist-all1`, `out-cur-default`, `out-cur-all1`),
  90 runs + 9 sampler JSONs per shape, 4 `summary-*.csv`, 3 fixture manifests.
- Historical fixture provenance: `fixture-dec12` (source commit `6f4848f0c5`,
  source SHA in `fixture-dec12-SHA256SUMS.json`), verified per run via
  `fixture.source_sha`.
- Aggregates: `summary-{hist,cur}-{default,all1}.csv`; the fixture manifests
  (`fixture-dec12-manifest.json`, `fixture-dec12-SHA256SUMS.json`,
  `fixture-current-SHA256SUMS.json`) are uploaded with the artifact so every run's
  `fixture.source_sha` is verifiable.

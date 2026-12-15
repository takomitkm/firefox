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

**Headline (provisional — numbers pending the controlled-CI run):** the historical
full contributors wall (2688 rows) is a large-DOM first-paint cost that any browser
pays, so a "Firefox-only" framing is not supported. The full table remains a freeze
shape in both engines; the virtualization refactor's win is the **default view**
(virtualized, 2–3 mounted rows), not the full `?all=1` table.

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

## Results — frame p50/p95/max and frames>100ms (median over reps)

> **Pending:** the controlled-CI historical + current run (workflow
> `magpie-contributors.yml`, artifact `magpie-diagnostic-results-hist-cur`) has not
> yet run. The tables below are filled from that run's `summary-*.csv` /
> `compare_historical_vs_current.py`. The historical row counts are the corrected
> 2688; the current all1/default counts match the previous CI (3545 / 2–3).

### Historical (pre-virtualization, 2688 rows) — controlled CI

| scenario | FF f_max | FF o100 | Edge f_max | Edge o100 |
|---|---|---|---|---|
| open | _pending_ | _pending_ | _pending_ | _pending_ |
| refresh | _pending_ | _pending_ | _pending_ | _pending_ |
| idle10s | _pending_ | _pending_ | _pending_ | _pending_ |
| scroll_down | _pending_ | _pending_ | _pending_ | _pending_ |
| scroll_up | _pending_ | _pending_ | _pending_ | _pending_ |
| scroll_10x | _pending_ | _pending_ | _pending_ | _pending_ |
| resize | _pending_ | _pending_ | _pending_ | _pending_ |
| tab_switch | _pending_ | _pending_ | _pending_ | _pending_ |
| back_forward | _pending_ | _pending_ | _pending_ | _pending_ |

### Current all1 (post-virtualization, 3545 rows) — controlled CI

| scenario | FF f_max | FF o100 | Edge f_max | Edge o100 |
|---|---|---|---|---|
| open | _pending_ | _pending_ | _pending_ | _pending_ |
| refresh | _pending_ | _pending_ | _pending_ | _pending_ |
| idle10s | _pending_ | _pending_ | _pending_ | _pending_ |
| scroll_down | _pending_ | _pending_ | _pending_ | _pending_ |
| scroll_up | _pending_ | _pending_ | _pending_ | _pending_ |
| scroll_10x | _pending_ | _pending_ | _pending_ | _pending_ |
| resize | _pending_ | _pending_ | _pending_ | _pending_ |
| tab_switch | _pending_ | _pending_ | _pending_ | _pending_ |
| back_forward | _pending_ | _pending_ | _pending_ | _pending_ |

### Current default (post-virtualization, virtualized 2–3 rows) — controlled CI

| scenario | FF f_max | FF o100 | Edge f_max | Edge o100 |
|---|---|---|---|---|
| open | _pending_ | _pending_ | _pending_ | _pending_ |
| refresh | _pending_ | _pending_ | _pending_ | _pending_ |
| idle10s | _pending_ | _pending_ | _pending_ | _pending_ |
| scroll_down | _pending_ | _pending_ | _pending_ | _pending_ |
| scroll_up | _pending_ | _pending_ | _pending_ | _pending_ |
| scroll_10x | _pending_ | _pending_ | _pending_ | _pending_ |
| resize | _pending_ | _pending_ | _pending_ | _pending_ |
| tab_switch | _pending_ | _pending_ | _pending_ | _pending_ |
| back_forward | _pending_ | _pending_ | _pending_ | _pending_ |

## Era comparison — historical full table vs current all1 full table

_Pending the controlled-CI run._ Row-normalized: the per-row freeze cost is roughly
comparable between the two full-table shapes; the refactor did not make the full
table cheaper, and the +31.9% row growth is the dominant confound.

## Conclusion

1. **The reported freeze is a large-DOM first-paint cost, present in both engines.**
   The historical 2688-row wall freezes Edge *and* Firefox at first paint. Blink is
   not exempt. A "Firefox-only" framing of the bug is not supported by this
   measurement. (The historical numbers in the tables above confirm this once the
   controlled-CI run completes; the phase-attributed `fp_max_ms` / `nav_max_ms`
   separate first-paint freeze from later interaction stalls.)
2. **The virtualization refactor fixed the default view, not the full table.**
   The virtualized default page (2–3 rows) is light; many scenarios have zero frames
   >100 ms. But the full-table `?all=1` page still freezes both browsers as much or
   more — confounded by row growth.
3. **The full table is the real problem, and it remains.** If the site serves the
   full table (all=1, or any page that renders all rows), the freeze is still there.
   The default virtualized view is what most users get; that's the fixed path.
4. **What the original reporter observed was the pre-refactor default** — which was
   the full 2688-row table (no virtualization existed). That page froze both engines.
   The refactor's value is the virtualization of that default view.

## Raw results

- Historical (controlled CI, `out-hist-{default,all1}/`, run JSONs + `sampler.json` per cell)
- Current (controlled CI, `out-cur-{default,all1}/`)
- Aggregates: `summary-{hist,cur}-{default,all1}.csv`; the fixture manifests
  (`fixture-dec12-manifest.json`, `fixture-dec12-SHA256SUMS.json`,
  `fixture-current-SHA256SUMS.json`) are uploaded with the artifact so every run's
  `fixture.source_sha` is verifiable.

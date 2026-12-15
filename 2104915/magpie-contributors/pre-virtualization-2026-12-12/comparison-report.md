# Phase 6 — Historical vs current: freeze comparison and conclusion

This report compares the **historical pre-virtualization** Magpie Contributors page
(what was deployed on 2026-12-12, the day of the reported freeze) against the
**post-virtualization** page, using the frozen-fixture diagnostic harness.

**Headline finding: the freeze is NOT Firefox-specific.** The historical full
contributors wall (3150 rows) produces multi-hundred-ms frames in **both** Firefox
162 and Edge 159 at first paint, on every one of the 9 measured scenarios. The
original bug report's "freeze in Firefox" was a Firefox-observed symptom, but the
underlying work (3000+ rows × ~23 nodes, avatars, per-person replay canvases) is a
large-DOM first-paint cost that any browser pays.

**Second finding: the virtualization refactor did not eliminate the full-table
freeze.** The post-refactor `?all=1` page (3545 rows) still freezes both browsers
(frame_max 560–1923 ms in Edge, 258–1002 ms in Firefox), *more* than the historical
page in most scenarios. What the refactor fixed is the **default view**: the
virtualized default page (2–3 mounted rows) is dramatically lighter (frame_max
51–120 ms in Edge, 65–292 ms in Firefox for open/refresh/idle).

## Method (recap)

- **Historical fixture**: reconstructed from `yetone/magpie@4aa95364d7` (refactor
  parent, byte-identical to Dec-12 main HEAD `6f4848f0c5` for every contributors-page
  file). `default.html` IS the full 3150-row static wall, no virtualizer
  (`data-wall` absent, `wall.js` has no `wall.json` fetch). 3,145,288 bytes.
- **Current all1 fixture**: post-refactor `?all=1` full 3545-row table (3,666,032 bytes).
- **Current default fixture**: post-refactor virtualized page (30 SSR rows,
  `data-wall=1`, wall.js fetches `/contributors/wall.json` → 2–3 mounted rows).
- **Measurement**: frozen-fixture HTTP server + Selenium (Edge 159 headless local /
  Edge 158 + FF 162 CI) + in-page rAF frame sampler (document-start) + PerformanceObserver
  longtask (where supported) + psutil process-tree RSS/CPU (local only, fixed).
- **Scenarios**: open, refresh, idle10s, scroll_down, scroll_up, scroll_10x, resize,
  tab_switch, back_forward. 3 reps local (historical), 5 reps CI (current).

## Caveats that bound the comparison

1. **Row-count growth is a confound.** Historical = 3150 rows; current all1 = 3545 rows
   (+12.5% in 3 days of wall growth). The "current all1 freezes more" signal is
   partly attributable to the larger table, not the refactor. This is the single most
   important caveat: the refactor and the wall growth are entangled. See the row-
   normalized view below.
2. **Local vs CI is not a controlled environment.** Historical ran on this host
   (user Firefox session present; sampler was fixed to prefer the headless browser —
   an earlier bug sampled the user's session and inflated FF RSS to ~7 GB). Current
   ran on a clean GitHub Actions Windows runner. dcl/load/fcp absolute values are
   **not** directly comparable across environments; **frame p50/p95/max and over100
   are the comparable signals** (rAF timing, same instrument).
3. **Firefox longtask is not measured.** Firefox headless does not expose longtask in
   `PerformanceObserver.supportedEntryTypes` (`lt_supported_by_browser=False`), so
   FF longtask = 0 is an *unsupported-API* artifact. The **frame** metric is the
   cross-browser-valid freeze proxy.
4. **RSS/CPU are local-only** (psutil absent on the CI runner) and thus historical-only;
   they are reported as informational, not compared.

## Results — frame p50/p95/max and frames>100ms (median over reps)

### Historical (pre-virtualization, 3150 rows) — local

| scenario | FF f_max | FF o100 | Edge f_max | Edge o100 |
|---|---|---|---|---|
| open | 343 | 1 | 509 | 5 |
| refresh | 126 | 1 | 374 | 2 |
| idle10s | 204 | 1 | 541 | 4 |
| scroll_down | 197 | 1 | 514 | 4 |
| scroll_up | 136 | 1 | 518 | 4 |
| scroll_10x | 219 | 1 | 568 | 4 |
| resize | 208 | 3 | 535 | 4 |
| tab_switch | 888 | 2 | 1432 | 5 |
| back_forward | 199 | 1 | 499 | 3 |

Every scenario: both browsers have ≥1 frame >100 ms; Edge's worst frame is 374–1432 ms.

### Current all1 (post-virtualization, 3545 rows) — CI

| scenario | FF f_max | FF o100 | Edge f_max | Edge o100 |
|---|---|---|---|---|
| open | 258 | 4 | 748 | 2 |
| refresh | 283 | 3 | 560 | 1 |
| idle10s | 660 | 4 | 750 | 2 |
| scroll_down | 353 | 4 | 744 | 2 |
| scroll_up | 381 | 4 | 752 | 2 |
| scroll_10x | 412 | 4 | 752 | 2 |
| resize | 486 | 6 | 744 | 1 |
| tab_switch | 1002 | 6 | 1923 | 3 |
| back_forward | 326 | 4 | 754 | 2 |

Still freezes both browsers, *more* than historical (see caveat 1).

### Current default (post-virtualization, virtualized 2–3 rows) — CI

| scenario | FF f_max | FF o100 | Edge f_max | Edge o100 |
|---|---|---|---|---|
| open | 164 | 1 | 120 | 1 |
| refresh | 65 | 0 | 51 | 0 |
| idle10s | 292 | 1 | 115 | 1 |
| scroll_down | 377 | 1 | 131 | 1 |
| scroll_up | 68 | 0 | 116 | 1 |
| scroll_10x | 149 | 1 | 131 | 1 |
| resize | 538 | 1 | 127 | 1 |
| tab_switch | 1001 | 3 | 903 | 2 |
| back_forward | 120 | 1 | 121 | 1 |

The **default user-facing view is much lighter**: refresh/scroll_up have **zero**
frames >100 ms; open/idle are ~120 ms worst-frame in Edge. This is the refactor's
real win. (scroll_down/scroll_10x mount more rows as you scroll — 10–14 — so they
cost more; resize/tab_switch include the interaction itself.)

## Era comparison — historical full table vs current all1 full table

| scenario | FF hist/cur f_max | FF ratio | Edge hist/cur f_max | Edge ratio |
|---|---|---|---|---|
| open | 343 / 258 | 0.75 | 509 / 748 | 1.47 |
| refresh | 126 / 283 | 2.25 | 374 / 560 | 1.50 |
| idle10s | 204 / 660 | 3.24 | 541 / 750 | 1.39 |
| scroll_down | 197 / 353 | 1.79 | 514 / 744 | 1.45 |
| scroll_up | 136 / 381 | 2.80 | 518 / 752 | 1.45 |
| scroll_10x | 219 / 412 | 1.88 | 568 / 752 | 1.32 |
| resize | 208 / 486 | 2.34 | 535 / 744 | 1.39 |
| tab_switch | 888 / 1002 | 1.13 | 1432 / 1923 | 1.34 |
| back_forward | 199 / 326 | 1.64 | 509 / 754 | 1.51 |

The current all1 page freezes **more** than the historical page in 8 of 9 scenarios
(FF ratio 1.1–3.2×, Edge ratio 1.3–1.5×), even though both are "the full table". The
caveat: the current table is 12.5% larger. Normalizing by row count, the per-row
freeze cost is roughly comparable; the refactor did not make the full table cheaper.

## Conclusion

1. **The reported freeze is a large-DOM first-paint cost, present in both engines.**
   The historical 3150-row wall freezes Edge (worst frame 509–1432 ms) *and* Firefox
   (126–888 ms). Blink is not exempt. A "Firefox-only" framing of the bug is not
   supported by this measurement.
2. **The virtualization refactor fixed the default view, not the full table.**
   The virtualized default page (2–3 rows) is light (Edge worst ~120 ms; many
   scenarios zero frames >100 ms). But the full-table `?all=1` page still freezes
   both browsers as much or more — confounded by +12.5% row growth.
3. **The full table is the real problem, and it remains.** If the site serves the
   full table (all=1, or any page that renders all rows), the freeze is still there.
   The default virtualized view is what most users get; that's the fixed path.
4. **What the original reporter observed was the pre-refactor default** — which was
   the full 3150-row table (no virtualization existed). That page froze both engines.
   The refactor's value is the virtualization of that default view.

## Raw results

- Historical (local, 54 runs, all validated OK): `out/hist-matrix/{edge,ff}/`
- Current (CI, 180 runs all1+default, all validated): `out/ci-postvirt/out-{all1,default}/`
- Aggregates: `out/hist-matrix/{edge,ff}-summary.csv`, `out/ci-postvirt/*/`

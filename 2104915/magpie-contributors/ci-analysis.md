# CI analysis — post-virtualization matrix (run 49460110445)

Cross-browser comparison and conclusion classification for the **post-virtualization**
frozen-fixture matrix, run on a GitHub-hosted Windows 2025 runner
(`workflow_dispatch`, hardcoded matrix). Raw results: `ci-results.csv`
(300 runs; 90 per shape + 30 variants).

## What ran

| Cell | Browsers | Shapes | Scenarios | Reps |
|---|---|---|---|---|
| matrix | Firefox 162 + Edge 158 | live default (virtualized, 2–3 rows) | 9 | 5 |
| matrix | Firefox 162 + Edge 158 | live all1 (full table, 3545 rows) | 9 | 5 |
| matrix | Firefox 162 + Edge 158 | static default (30-row SSR table, wall.json 404) | 9 | 5 |
| variants | Firefox 162 + Edge 158 | live default, variants A/B/C/D3/E1 | open | 3 |

Validation: every cell is gated (`rows` band, `#wall` descendants floor, rAF
samples present) — all 300 runs validated OK.

## Headline

**The freeze scales with the rendered row count, and both engines pay it.**

| Shape | Rendered rows | FF f_max median (min–max) | FF o100 med | Edge f_max median (min–max) | Edge o100 med |
|---|---|---|---|---|---|
| live default (virtualized) | 2–3 | 149 (59–1055) | 1 | 120 (47–958) | 1 |
| static default (30-row SSR) | 30 | 135 (56–1019) | 1 | 120 (43–930) | 1 |
| live all1 (full table) | 3545 | **400 (187–1010)** | **4** | **751 (558–1974)** | **2** |

Medians over the 9 scenarios (variant A). The 1055/958/1019/930 maxima in the
light shapes are all `tab_switch` (the window switch itself); excluding it the
light shapes top out at ~120–540 ms.

- **Full table (3545 rows)**: FF ≥187 ms worst frame in every scenario, 3–6
  frames >100 ms; Edge 558–1974 ms worst frame. The freeze is present in **both**
  engines. Blink's absolute worst frames are the *larger* of the two on this shape.
- **Virtualized default (2–3 rows)**: `refresh` has **zero** frames >100 ms in both
  browsers; `scroll_up` is zero in Firefox and one just-over-threshold frame
  (115 ms) in Edge. Worst non-interaction frames ≤131 ms Edge / ≤538 ms FF
  (resize and scroll_down mount more rows — 10–14 — and cost more).
- **30-row static table**: about as light as the virtualized default (medians
  135/120 ms; worst non-tab_switch frame 297 ms FF / 130 ms Edge). 30 rows stays
  in the light class; 3545 rows is the freeze class.

## Per-scenario — full table (`all1`, 3545 rows)

| scenario | FF f_max | FF o100 | Edge f_max | Edge o100 |
|---|---|---|---|---|
| open | 242 | 3 | 755 | 1 |
| refresh | 283 | 4 | 560 | 1 |
| idle10s | 687 | 3 | 750 | 2 |
| scroll_down | 615 | 4 | 743 | 2 |
| scroll_up | 381 | 4 | 765 | 2 |
| scroll_10x | 384 | 4 | 753 | 2 |
| resize | 486 | 6 | 744 | 1 |
| tab_switch | 1005 | 6 | 1923 | 3 |
| back_forward | 300 | 4 | 761 | 2 |

## Per-scenario — virtualized default (2–3 rows)

| scenario | FF f_max | FF o100 | Edge f_max | Edge o100 |
|---|---|---|---|---|
| open | 295 | 1 | 120 | 1 |
| refresh | 65 | 0 | 48 | 0 |
| idle10s | 292 | 1 | 115 | 1 |
| scroll_down (10 rows mounted) | 529 | 1 | 131 | 1 |
| scroll_up | 68 | 0 | 116 | 1 |
| scroll_10x (14 rows mounted) | 149 | 2 | 131 | 1 |
| resize | 538 | 1 | 127 | 1 |
| tab_switch | 1000 | 2 | 922 | 2 |
| back_forward | 120 | 1 | 121 | 1 |

## Per-scenario — static default (30 rows)

| scenario | FF f_max | FF o100 | Edge f_max | Edge o100 |
|---|---|---|---|---|
| open | 94 | 0 | 130 | 1 |
| refresh | 73 | 0 | 46 | 0 |
| idle10s | 294 | 1 | 130 | 1 |
| scroll_down | 297 | 1 | 117 | 1 |
| scroll_up | 160 | 1 | 129 | 1 |
| scroll_10x | 117 | 1 | 124 | 1 |
| resize | 98 | 0 | 118 | 1 |
| tab_switch | 999 | 3 | 896 | 2 |
| back_forward | 105 | 1 | 118 | 1 |

## Variant isolation — virtualized default, open

| variant | FF load | FF f_max | FF o100 | Edge load | Edge f_max | Edge o100 |
|---|---|---|---|---|---|---|
| A (baseline) | 522 | 149 | 1 | 1057 | 120 | 1 |
| B (hide `.cw-wrap`) | 441 | 79 | 0 | 1102 | 118 | 1 |
| C (empty `tbody`) | 400 | 98 | 0 | 1054 | 114 | 1 |
| D3 (no filters/backdrop) | 602 | 78 | 0 | 1070 | 133 | 1 |
| E1 (observer no-op) | 443 | 101 | 1 | 1089 | 112 | 1 |

Readings:
- **Firefox**: baseline 149 ms worst frame drops to 78–101 ms when the wall is
  hidden (B), the table body is emptied (C), filters are removed (D3), or the
  Resize/Intersection/Mutation observers are no-oped (E1). The residual FF cost on
  the virtualized default is wall rendering + filter work + observer work.
- **Edge**: ~120 ms in every variant, unchanged by B/C/D3/E1 — the residual Edge
  cost is not attributable to those factors at this granularity (consistent with
  the per-person replay / fixed chrome dominating first paint).
- E2 (external-resource isolation) was added to the harness but **not run in this
  CI matrix** (the workflow's `--variants` list is A/B/C/D3/E1); E2 ran in the
  earlier local smoke.

## Limitations

1. **Firefox longtask is not measured** — FF headless does not expose `longtask`
   in `PerformanceObserver.supportedEntryTypes` (`lt_supported_by_browser=False`),
   so FF longtask=0 is an unsupported-API artifact. The rAF **frame** metric is
   the cross-browser-valid freeze proxy.
2. **RSS/CPU absent in CI** — psutil is not installed on the runner; `system`
   fields are null. Memory was measured in the local historical runs instead.
3. **Browser versions differ across environments**: CI Edge 158, local Edge 159;
   Firefox 162 both. All conclusions are about *classes* of behavior, not
   micro-deltas across versions.
4. **static vs live default is not a controlled virtualization A/B** — the static
   shape serves the 30-row SSR table (wall.json 404); the live shape serves the
   2-row virtualized page. Different DOM, different content mounted; compare them
   as two shapes, not one variable.
5. **`tab_switch` includes the switch interaction** (~900–1000 ms in both
   browsers, every shape) — it is an artifact of the scenario, not page cost.

## Conclusion classification

- **Freeze shape = the full table (3000+ rendered rows).** Both engines pay
  multi-hundred-ms frames; Blink's are the larger in absolute terms. A
  "Firefox-only freeze" framing is not supported by this matrix.
- **The virtualized default is the fixed path.** 2–3 mounted rows: many scenarios
  have zero frames >100 ms; worst non-tab_switch frames ≤131 ms Edge / ≤538 ms FF
  (resize/scroll_down mount 10–14 rows and cost more).
- **The full table remains unfixed.** `?all=1` (or any full-table render) still
  freezes both browsers. This is consistent with the pre-virtualization
  reconstruction (`../pre-virtualization-2026-12-12/comparison-report.md`), where
  the Dec-12 default — which *was* the full 3150-row table — froze both engines
  (FF 126–888 ms, Edge 374–1432 ms worst frame).
- **Variant isolation on the virtualized default** points FF's residual cost at
  wall rendering + filters + observers (B/C/D3/E1 all cut it), while Edge's
  residual ~120 ms is unchanged by those variants.

## Reproduce

```bash
# from ci-results.csv
python compare_ci.py --csv ci-results.csv
```

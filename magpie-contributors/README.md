# Magpie Contributors page — Firefox (Gecko) vs Blink diagnostic harness

Target: the contributors wall at `https://usemagpie.ai/docs/contributors` (live page).

## Why this package exists

Bug 2104915 tracked a freeze on this page in Firefox 162. Earlier investigation
([[edge-159-wall-trace-comparison]], [[magpie-contributors-bounded-dom]]) concluded the
DOM was ~82k descendants with `content-visibility:auto` parts, and a web-side fix (server
pagination) exists only on a fork branch. **The live page has since changed**: the default
page now server-renders only 30 rows and `wall.js` virtualizes the table via
`/contributors/wall.json` (~25 mounted rows). The full 3545-row static table survives only
in `?all=1` (3,665,665 bytes HTML, 89 `.cw-part` tables) or when `wall.json` is blocked /
JS disabled — that is the shape this harness measures, plus the default virtualized page
as a control.

## Contents

- `diag_harness.py` — the single harness. Pure stdlib + selenium + psutil.
- `fixture/` — frozen snapshot of the live page (default + `?all=1`), its CSS/JS and
  `wall.json`/`replay.json`, plus `SHA256SUMS.json` (fetch timestamps + hashes).
- `fixture_build.py` — re-downloads the fixture (run only when the site changes).
- `../.github/workflows/magpie-contributors.yml` — GitHub Actions runner for the matrix.

## Subcommands

```
python diag_harness.py serve --port 8801        # serve fixture (blocking)
python diag_harness.py run --browser firefox --page all1 --profile fresh \
    --scenario open --rep 1 [--static] [--capture] --outdir out --port 8801
python diag_harness.py matrix --browser firefox --page all1 --profile fresh \
    --reps 5 [--static] --outdir out --port 8801
python diag_harness.py variants --browser firefox --page all1 --profile fresh \
    --reps 5 [--static] --outdir out --port 8802
python diag_harness.py aggregate --indir out --outcsv summary.csv
```

## What each run records

- wall-clock (`wall_s`), Navigation Timing (`dcl/load/ttfb`), FCP.
- rAF frame deltas: `p50/p95/max_ms`, count `>100ms` and `>50ms`.
- Long Tasks API entries **only where supported** (`lt_supported_by_browser` distinguishes
  "not supported" from "supported but zero entries"). Firefox 162 does **not** list
  `longtask` in `PerformanceObserver.supportedEntryTypes`, so its `frames.max_ms` is the
  authoritative long-task proxy.
- DOM shape after the scenario (rows, `#wall *` descendants, parts, details, imgs, wall
  rect, `.cw-wrap` computed style, first parts' `content-visibility`).
- Root-browser RSS/CPU samples (psutil, 300 ms cadence, bounded to 400 samples).

## Scenario matrix (per browser x page x profile)

`open` (first paint+load), `refresh`, `idle10s`, `scroll_down`, `scroll_up`, `scroll_10x`,
`resize` (1280→760→1280), `tab_switch`, `back_forward`. Default 5 reps.

## cw-wrap variants (DevTools-style injected CSS, never committed)

- `A` — unmodified.
- `B` — `.cw-wrap{display:none!important}`.
- `C` — hide `.cw-wrap table.cw tbody` (keep wrapper box, drop contents).
- `D1/D2/D3` — disable `transition` / `animation` / `filter+backdrop-filter` separately.
- `E1` — replace ResizeObserver/IntersectionObserver with no-ops (code-path confirmed in
  `wall.js`).
- `E2` — set `window.posthog=undefined` (array.js 404 already proves it is absent on the
  live site; this isolates any residual page-authored analytics).

Note: `display:none` removes the wrapper from layout — a B-vs-A difference cannot be
attributed to paint alone (see task Phase 3 caveat).

## Capture

Only the first `open` run of a matrix captures a profile (`profile.json`, Firefox
`MOZ_PROFILER_STARTUP` dump on shutdown) or Chromium trace. Raw files are kept locally;
the run JSON records only filename + bytes + SHA-256.

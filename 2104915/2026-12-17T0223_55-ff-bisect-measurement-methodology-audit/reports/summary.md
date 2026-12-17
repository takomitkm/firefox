# Firefox contributors-page historical bisect — summary

## Question 1: Does the original historical page reproduce the severe stall in a clean Firefox 162 profile?

- Revision `5c5d09b289`: load=1331.0ms, FCP=1085.0ms, peak CPU=92.5%, DOM nodes=83316
- Revision `7b4e8f5e6e6d`: load=1083.0ms, FCP=944.0ms, peak CPU=92.0%, DOM nodes=51327
- Revision `8d91dd01b98a`: load=367.0ms, FCP=243.0ms, peak CPU=93.0%, DOM nodes=296

## Question 2: Does the current page in the fork reproduce the same stall?

- The fork's `perf/contributors-bounded-dom` branch (bounded-DOM/pagination) is NOT used as the historical application source per the task. The current upstream virtualized page (8d91dd01b98a+) is measured in Track A and Track B.

## Question 3: Does the page built from upstream historical source differ structurally from the current fork test page?

- Historical full wall (pre-virtualization, measured): 296-83316 DOM nodes, 66-89 `.cw-part` tables (all pre-virtualization revisions render a full static wall).
- Virtualized page (8d91dd01b98a+): ~49 KB lean head, 374 initial DOM nodes, `wall.json` + 15-30 mounted rows.

## Question 4: What exact commit first introduces the reproducible regression?

- First BAD by the frozen-data (Track B) predicate: `7b4e8f5e6e6d`
- **WARNING: non-monotonic results — ordinary git bisect is not conclusive.**

## Question 5: What was the page structure immediately before and after that commit?

- `5c5d09b289`: DOM=83316, wallRows=3545, cwParts=89, replayCanvases=2
- `7b4e8f5e6e6d`: DOM=51327, wallRows=2624, cwParts=66, replayCanvases=2
- `8d91dd01b98a`: DOM=296, wallRows=2, cwParts=0, replayCanvases=3

## Question 6: How much did FCP, DCL, Load and font readiness change?

| Revision | FCP (ms) | DCL (ms) | Load (ms) | Fonts (ms) |
|---|---:|---:|---:|---:|
| `5c5d09b289` | 1085.0 | 1117.0 | 1331.0 | 1180.0 |
| `7b4e8f5e6e6d` | 944.0 | 972.0 | 1083.0 | 998.0 |
| `8d91dd01b98a` | 243.0 | 256.0 | 367.0 | 265.0 |

## Question 7: How much did peak single-core CPU utilization change?

| Revision | Peak thread CPU (%) | P95 (%) | P99 (%) | Aggregate (core-eq) |
|---|---:|---:|---:|---:|
| `5c5d09b289` | 92.5 | 8.4 | 51.6 | 4.2 |
| `7b4e8f5e6e6d` | 92.0 | 8.7 | 56.4 | 5.8 |
| `8d91dd01b98a` | 93.0 | 8.5 | 37.9 | 3.9 |

## Question 8: Was the regression primarily DOM construction, style, layout/reflow, font, replay, or images?

- The harness measures DOM node count, replay canvas count, image failure count, and long tasks. The dominant signal (large static DOM, many `.cw-part` tables, replay canvas count) is compared per revision in `page-structure.jsonl`.

## Question 9: Does the December 14 virtualization change eliminate the issue under the same frozen-data conditions?

- The virtualization commit (`8d91dd01b98a`) is measured under frozen data (Track B); see revision-metrics.csv for its load/CPU vs the pre-virtualization revision.

## Question 10: Can the issue still be reproduced through `?all=1` after virtualization?

- `5c5d09b289` ?all=1: load=1514.0ms, peak CPU=96.9%, DOM=83316
- `7b4e8f5e6e6d` ?all=1: load=1056.0ms, peak CPU=101.5%, DOM=51327
- `8d91dd01b98a` ?all=1: load=1650.0ms, peak CPU=101.6%, DOM=84346

## Question 11: Which observations are historical reconstruction results, and which rely on current online fallback data?

- Track A = historical reconstruction (revision's own source + build pipeline + reachable tags).
- Track B = frozen-data renderer (frozen pre-virtualization data, revision's renderer).
- Fallback data usage is recorded in `data-provenance.json` (produced by the build jobs).

## Question 12: What remains unproven?

- Whether the regression reproduces on a Windows GitHub Actions runner vs the original reporter's environment.
- Whether the exact thresholds chosen for the BAD predicate match the reporter's subjective stall.
- Whether any measurement is confounded by browser-cache or profile-initialization effects (cold vs warm is recorded separately).


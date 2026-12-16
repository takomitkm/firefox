# 2104915/magpie-contributors/ff-bisect-history

Bug 2104915 phase — **contributors-page history bisect** (run 49888891828).

Reconstructs the historical Chinese contributors page
(`/docs/zh/contributors`) across 86 upstream `yetone/magpie` revisions
(2026-11-15 .. 2026-12-16), measures each in a clean Firefox 162 profile on
GitHub-hosted Windows, and bisects the commit that first introduced the
severe rendering freeze. This is a text/CSV/JSON round: the raw 367 MB CPU
samples stay on the CI runner (the final artifact set is at
`ff-contributors-bisect-final` run 49888891828); this directory holds the
aggregated results and the analysis.

## What is here

| File | Contents |
|---|---|
| `analysis-report-run-49888891828.md` | The full analysis report (headline findings + Q1-Q12) |
| `summary.md` | Raw per-job summary (job status, track, revision, mode) |
| `revision-metrics.csv` | Per-revision metrics (load, DCL, FCP, LCP, fonts, maxRafGap, peak CPU, DOM, cw-part, hung) |
| `revision-order.txt` | Chronological revision order used by the bisect |
| `bisect-result-report-method.json` | Bisect result under the run's predicate (load>=2000 OR maxRafGap>=500) — **maxRafGap was broken in this run** (see below), so this under-reports BADs |
| `bisect-result-true-maxrafgap.json` | **Corrected** bisect result: maxRafGap recomputed from the raw `rafGaps` deltas |
| `reanalyze_maxrafgap.py` | The recompute script (adds `_trueMaxRafGap` per result, re-classifies) |

## Headline findings

1. **The severe freeze is a property of the large static wall, NOT a single
   regression commit.** With the TRUE max frame gap, **all 85 Track B
   revisions freeze 1.7-12.4 s** handling the frozen 3577-person wall — the
   freeze is present from the earliest revision measured. The run's own
   `nav.maxRafGap` was broken (a `setTimeout` race, fixed in `18f6d4c`), so
   the report recomputes it from the raw `rafGaps`; this directory's
   `bisect-result-true-maxrafgap.json` is that corrected classification
   (**85/85 BAD, no GOOD baseline**).
2. **Track A (own data) confirms it:** 53 revisions, `gap_max` 1715-11289 ms
   (median 2686 ms); 47/53 freeze >2 s, 7/53 >5 s. The worst:
   `5c5d09b289` default-rep0-cold = **11.3 s frame gap**, load 11.2 s.
3. **The structure is deterministic and evolves at known commits:**
   `4168833c` adds the replay set; `7b4e8f5e` adds `.cw-part` tables;
   `ac130cbd` brings the wall to ~64k DOM; the wall grows 47k→84k DOM /
   0→91 cw-part as credits accrue; `8d91dd01b9` virtualizes it (295 DOM).
4. **Virtualization (`8d91dd01b9`) is a partial fix, not complete:** the
   default route drops to 295 DOM but still shows 2-10 s frame gaps (the
   replay animation runs); `?all=1` still renders the full 84k-DOM wall.

## Method notes

- **Token-free complete build (new this round):** the wall build resolves
  GitHub identities; without a token it left people out (2748 vs 3577). The
  workflow's `collect` job builds the four identity caches with a
  fine-grained PAT and `seed_caches.py` writes them as the build's `before`,
  so the build jobs run token-free AND complete.
- **maxRafGap bug (found + fixed this round):** the run's `nav.maxRafGap`
  was set via a `setTimeout(5100)` that raced with result collection,
  staying at 0/~100 ms while the real gaps were in `rafGaps`. `18f6d4c`
  computes it from the deltas at `done()`; this round's report recomputes
  it from the raw `rafGaps` for the run's data.
- **replay-div validation (found + fixed):** early wall revisions lack the
  `#replay` div (added `4168833c`), which failed validation. `d864317` only
  requires replay when there is no wall table.

## Re-running

The workflow is `.github/workflows/ff-contributors-history-bisect.yml` on
`takomitkm/magpie` (fork, `workflow_dispatch`-only). See the report's
"Method notes" and the fork's `ff-bisect/` harness directory.

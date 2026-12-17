# 2104915/magpie-contributors/ff-bisect-end-to-end

End-to-end Firefox contributors-page research (Bug 2104915 diagnostic line),
2026-12-17. This is the text/JSON archive of the study whose executable
harness and workflow live in `takomitkm/magpie` branch
`ff-research/end-to-end`.

## Runs

| Run | Purpose | Result |
|---|---|---|
| 49888891828 | old harness, full history | freeze verdicts INVALID; build/data history usable |
| 49944020099 | methodology fix validation | 8/8 green; document-start probe proven |
| 49960540172 | 4-condition diagnostic (5 cold/condition) | 9/9 green; stall = first-frame delay, non-deterministic |
| **49962554436** | **full history — 86 revisions × Track A/B** | **30/30 green; 79 BAD / 7 GOOD, non-monotonic** |

## Headline conclusions

- **No first-bad commit.** All pre-virtualization full-wall revisions stall
  (79/86 BAD); the 7 GOODs are scattered and mostly the post-virtualization
  lean route. No GOOD→BAD monotonic transition. `first_bad` in the bisect
  artifact is an artifact of sequence order, not a regression.
- **The stall is a freeze BEFORE the first rAF callback, not a multi-second
  inter-frame gap.** Full run: first-frame stall median 991–1061 ms, but max
  inter-frame gap median only 126–152 ms (Track A/B). The old run's
  "multi-second rAF gaps" were a broken-metric artifact.
- **One structural cliff:** DOM 84,213 → 296 at `8d91dd01b98a`
  (virtualization); `?all=1` still renders the full wall. Virtualization is
  a partial fix (lean default, heavy `?all=1`).
- **`credits-cli.mjs wall` exits 0 even on failure** — exit code is not a
  completeness signal; builds must be verified by output + SHA-256.
- **High variance**: within one revision first-frame stalls span 68–5571 ms
  across cold reps; 3–5 reps cannot classify a revision deterministically.
- **Local C1–C8 causal controls (8 conditions × 5 cold profiles):** replay
  has NO measurable effect on the first-frame stall (paired firstRaf deltas
  +0.6/+8.8/+2.1/+3.1 ms); the full static wall raises firstRaf ~50–60 ms
  within a batch; a fixed ~200–220 ms inter-frame gap of UNKNOWN source
  dominated `maxFrameStall` in every condition (attribution used `firstRaf`);
  between-batch variance on the same URL (firstRaf ~176 vs ~90–99 ms) exceeded
  the wall effect. Not part of CI; order not randomized. See
  `docs/causal-controls-design.md` and `data/causal-analysis.json`.

## Files

| Path | Contents |
|---|---|
| `report-final.md` | Final report, sections A–H (architecture, data, history, results, causal analysis, bisect verdict, fix suggestions, limitations) |
| `report-diagnostic.md` | Diagnostic matrix run 49960540172 (D1–D4, 5 cold runs each) |
| `README-source-repo.md` | The harness/workflow README from the research branch |
| `docs/page-generation-architecture.md` | Build/injection chain, two checkouts, `wall` exit-0 trap |
| `docs/historical-analysis.md` | 6 key commits audited by actual diff |
| `docs/methodology.md` | Document-start probe, watchdog, deviations (BiDi), gaps |
| `docs/metrics.md` | Metric definitions; firstRafDelay vs maxInterFrameGap; terminology |
| `docs/data-provenance.md` | Snapshot scheme, coverage, token isolation, dist/npm gaps |
| `docs/limitations.md` | Explicit UNKNOWN / unproven register |
| `docs/causal-controls-design.md` | C1–C8 wall/replay control design + status |
| `data/revision-metrics.csv` | Full-run per-revision aggregated metrics (86 × tracks/routes) |
| `data/bisect-result.json` | Full-run classification (79 BAD / 7 GOOD) |
| `data/revision-order.txt` | Chronological revision order |
| `data/full-run-analysis.json` | Recomputed statistics + DOM timeline from `analyze_full_run.py` |
| `data/diagnostic-analysis.json` | Diagnostic D1–D4 statistics from `analyze_diagnostic.py` |
| `data/causal-analysis.json` | Local C1–C8 causal contrasts (stall/firstRaf/maxGap) |
| `FILELIST.txt` | Manifest of files in this directory |
| `SHA256SUMS.txt` | Checksums of all files in this directory |
| `analyze_full_run.py`, `analyze_diagnostic.py`, `raf_metrics.py`, `analyze_causal.py`, `run_causal_matrix.py` | Recompute scripts (run from a checkout with the CI artifacts) |

## Reproduce

The raw CI artifacts (per-revision JSON, CPU samples, env manifests) stay in
GitHub Actions run artifacts with the usual retention; this archive keeps the
text/CSV/JSON summary only (per the standing "text-only archive" rule).
Re-run the analysis against a fresh artifact download with:

```
python analyze_full_run.py <final>/revision-metrics.jsonl <final>/bisect-result.json out.json
python analyze_diagnostic.py <extracted-artifacts-dir> diag.json
```

## Honest limitations

No Firefox Profiler/ETW thread attribution; no C1–C8 controls in CI (local
browser contrasts ran separately); the real production page was NOT measured
with a proven document-start probe (BiDi `addPreloadScript` registers but does
not execute in the current selenium/Firefox combination — see
`docs/limitations.md`); Node/npm versions unpinned. These are reported as
limitations, not papered over.

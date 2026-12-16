# 2104915/magpie-contributors

Bug 2104915 phase — Magpie Contributors page (Gecko vs Blink) diagnostic.

This phase builds and runs a **frozen-fixture diagnostic harness** that measures
the contributors-wall freeze in Firefox 162 (Gecko) against Edge (Blink)
on GitHub-hosted Windows, following a fixed 5-phase experimental protocol
(baseline, 9-scenario matrix × reps, cw-wrap variants A–E isolation, cross-browser
profile comparison, conclusion classification). Raw profiles stay on the runner;
this directory holds text/CSV/JSON results and the audits.

## What is here

| File | Contents |
|---|---|
| `README.md` | This overview + reproduce instructions |
| `workflow-audit.md` | GHA workflow correctness audit (3 real defects found + fixed) |
| `harness-audit.md` | Harness instrumentation correctness audit (preload composition, mode-aware DOM gate, E2 network block) |
| `smoke-results.csv` | Local 8-run acceptance smoke (FF162+Edge × default/all1 × open × 2) |
| `smoke-report.md` | Smoke analysis + acceptance-criteria verification |
| `ci-results.csv` | CI matrix results (default+all1 × live/static × 9 scenarios × 5 reps, FF+Edge) |
| `ci-analysis.md` | Cross-browser comparison + conclusion classification |
| `compare_ci.py` | Analysis script for `ci-results.csv` (cross-browser + variant isolation tables) |
| `SHA256SUMS.txt` | Checksums of all files in this directory |
| `magpie-contributors/fixture-dec12/` | Corrected Dec-12 historical fixture (`6f4848f0c5`, 2688-row wall) + `fixture-manifest.json`/`SHA256SUMS.json` |

## Reproduce

The harness lives at `magpie-contributors/` in the repo; the workflow at
`.github/workflows/magpie-contributors.yml`.

```bash
# local, one cell
python magpie-contributors/diag_harness.py run --browser firefox --page all1 \
    --profile fresh --scenario open --rep 1 --outdir out --port 8801

# local, full matrix for one browser/page
python magpie-contributors/diag_harness.py matrix --browser firefox --page all1 \
    --profile fresh --reps 5 --outdir out --port 8801

# local, variant matrix
python magpie-contributors/diag_harness.py variants --browser firefox \
    --page default --reps 3 --variants A,B,C,D3,E1,E2 --outdir out --port 8802

# local, 8-run acceptance smoke
python magpie-contributors/diag_harness.py smoke --outdir out --port 8803

# aggregate
python magpie-contributors/diag_harness.py aggregate --indir out --outcsv summary.csv
```

CI: dispatch `Magpie Contributors Firefox vs Blink diagnostic` on the
`bug-2104915-artifacts` branch (manual `workflow_dispatch`). The matrix is
hardcoded because fork dispatch drops `workflow_dispatch` inputs.

## Frozen fixture

`magpie-contributors/fixture/` holds the **current** (post-refactor) live-page
snapshot (`default.html`, `all1.html`, CSS/JS, `wall.json`, `replay.json`) with
`SHA256SUMS.json`. The live page changed: the default page now server-renders 30
rows and `wall.js` virtualizes via `/contributors/wall.json`; the full 3545-row
table survives only in `?all=1` or when `wall.json` is blocked / JS disabled. The
harness measures both shapes (live default = virtualized ~2-5 mounted rows; static
default = full 30-row table; all1 = 3545 rows).

`magpie-contributors/fixture-dec12/` holds the **historical** Dec-12 page (built
from `6f4848f0c5`, 2688-row wall, no virtualizer, `default.html` IS the full
table). The harness switches via `--fixture-dir`; `Handler.kind()` discriminates
the two automatically (presence of `all1.html`).

## Conclusion

See `ci-analysis.md`. In short: the freeze signal is measured as multi-hundred-ms
frames on the full table (all1) in **both** browsers, and the `cw-wrap` variants
isolate whether the wall is the contributor; the default virtualized page (2-5
mounted rows) is far lighter and does not reproduce the original freeze shape.
The phase-attributed view (see the pre-virtualization comparison) refines this:
Firefox pays the full-table cost **at first paint** (`fp_max` >100 ms), Edge pays
it during **interaction/scroll phases** (`fp_max` 56–60 ms but whole-scenario
`f_max` 446–1452 ms).

## Pre-virtualization reconstruction (2026-12-12)

The reported freeze was observed on the **pre-refactor** page (no virtualization:
the default WAS the full wall). To attribute it correctly, the exact Dec-12 page
was reconstructed and measured under the same harness — see
`pre-virtualization-2026-12-12/`:

- `comparison-report.md` — historical vs current freeze comparison + conclusion.
  **The freeze is not Firefox-specific**: the historical wall freezes both Firefox
  162 and Edge — Firefox at first paint (`fp_max` 95–171 ms), Edge during
  interaction/scroll phases (`fp_max` 56–60 ms, `f_max` 446–1452 ms). The refactor
  fixed the *default* view (2–3 rows, `fp_max` <100 ms both engines) but the full
  `?all=1` page still freezes both browsers.
- `fixture-dec12/` (in `magpie-contributors/`) — the **corrected** Dec-12 page:
  built from `yetone/magpie@6f4848f0c5` (the actual Dec-12 main HEAD), a
  2688-row wall, no virtualizer. `fixture-manifest.json` + `SHA256SUMS.json`
  record the source SHA and per-file hashes.
- `phase1-version-identification.md` — the Dec-12 version identification
  (corrected: source is `6f4848f0c5`, not the refactor parent `4aa95364d7`).
- `fidelity-audit.md` — DOM shape, virtualizer absence, browser-load verification.
- `harness-changes-audit.md` — the `--fixture-dir` harness changes + 3 defects
  fixed + the 2026-12-15 correctness upgrade (browser identity, CPU tree
  sampling, frame phase attribution).

> The earlier reconstruction (from `4aa95364d7`) is kept under
> `pre-virtualization-2026-12-12/fixture/` as a **separate documented reference**
> (page-files byte-identical, but generated-wall content from Dec-14 — 3150 rows,
> superseded by the corrected 2688-row Dec-12 wall).

## History bisect (2026-12-17)

`ff-bisect-history/` reconstructs the contributors page across 86 upstream
revisions (2026-11-15 .. 2026-12-16), measures each in a clean Firefox 162
profile, and bisects the freeze. Headline: **the severe freeze is a property
of the large static wall, not a single regression commit** — with the true
max frame gap, all 85 Track B revisions freeze 1.7-12.4 s handling the
frozen 3577-person wall, present from the earliest revision measured.
Virtualization (`8d91dd01b9`) drops the initial DOM to 295 but the replay
animation still yields 2-10 s frame gaps (a partial fix, not complete).
See `ff-bisect-history/README.md` and `analysis-report-run-49888891828.md`.

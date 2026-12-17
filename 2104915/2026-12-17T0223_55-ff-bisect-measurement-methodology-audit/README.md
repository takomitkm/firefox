# 2026-12-17T0223_55-ff-bisect-measurement-methodology-audit

Bug 2104915 — audit and fix of the Firefox contributors-wall measurement
methodology, before any full historical re-scan. Fork deliverables live on
`takomitkm/magpie` branch `ff-fix/measure-methodology` (commits `7f216371`,
`077a9a84`, `967102a9`). This artifacts entry is the standing push rule.

## Verdict

- **P0 confirmed:** the old `measure_firefox.py` injected its rAF observer AFTER
  `driver.get()` returned; with the default `pageLoadStrategy=normal` that call
  blocks until `load`, so the wall-construction freeze was over before the
  observer existed. The old `maxRafGap` also raced a `setTimeout(5100)` with
  result collection, staying at 0/~100 ms. The prior bisect's freeze numbers
  were therefore not a measurement of the freeze.
- **Fix:** new document-start `probe.mjs` injected by `serve.mjs` /
  `serve_frozen.mjs` at the top of `<head>` (before any author script; no CSP on
  any revision blocks it). It separates `timeToFirstRaf` (install→first frame)
  from inter-frame `rafGaps`, and exposes `maxFrameStall =
  max(timeToFirstRaf, maxRafGap)`. `measure_firefox.py` uses
  `pageLoadStrategy='none'`, sets the watchdog deadline BEFORE `get()`, polls
  `window.__ffProbe.done`, and force-kills a timed-out driver.
- **Validation run 49944020099** (3 revisions: `7b4e8f5e6e6d`, `5c5d09b289`,
  `8d91dd01b98a`; Track A + Track B; 3 fresh profiles each): **8/8 jobs green,
  zero hangs, zero probe errors.** The probe captured freezes the old harness
  missed: `trackA-5c5d09b-default-rep0-cold` `maxFrameStall=5142 ms`,
  `trackB-5c5d09b-rep0-cold` `6341 ms`, `trackB-7b4e8f5e6e6d-rep0-cold`
  `2934 ms`. In every case the freeze is dominated by `timeToFirstRaf`, not
  inter-frame gaps — exactly what the fix separates.
- **Virtualization (`8d91dd01`):** default route genuinely lean (296 DOM,
  ~0.2 s stall); `?all=1` full wall still freezes ~1.1–1.4 s; one default run
  showed `maxRafGap=2083 ms` — a post-first-frame replay freeze.
- **The freeze is highly variable** (5142/985/960 ms across three cold reps of
  one revision) — this is real, and explains the old non-monotonic bisect.
- **Caveat:** Firefox 162's `longtask` observer accepts the type but delivers
  zero entries during 5 s freezes; `longtaskSupported=true` must NOT be read as
  "no long tasks". `maxFrameStall` is the authoritative freeze signal.

## Files

- `reports/measurement-methodology-validation.md` — full validation report
  (committed to the fork as `ff-bisect/validation-report-measurement-methodology.md`).
- `reports/diagnostic-matrix-summary.txt` — per-track/revision/route/mode metric table.
- `reports/bisect-result.json`, `reports/revision-metrics.csv`, `reports/summary.md`
  — aggregation outputs from run 49944020099 (after the new metric format).
- `scripts/test_probe_inject.mjs` — 8 checks: document-start injection, no-head
  fallback, literal substitution, no duplicate.
- `scripts/test_probe_behavior.mjs` — 11 checks: fast page, freeze-before-first-frame,
  mid-stream freeze, settle gating, live `maxFrameStall`.

Raw CPU samples (3–5k lines/file) and the full per-run JSONs remain in the CI
artifacts of run 49944020099; only slim text is archived here.

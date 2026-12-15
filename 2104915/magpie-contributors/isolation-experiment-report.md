# Isolation experiment report — Magpie contributors historical page (2026-12-16)

**Status: results pending the isolation CI run.** This report documents the
harness fixes (completed, unit-tested) and the isolation experiment design
(implemented); the numeric tables are filled from the isolation CI run's artifact
(`magpie-isolation-results`) once it completes.

## A. Harness fix record

| Problem | Fix | Test / CI evidence |
|---|---|---|
| Negative CPU delta | `_tree_cpu_delta` sums over **live** PIDs only; exited PIDs excluded (never negative); new PIDs use 0; backwards counter clamped | `test_tree_cpu_delta_exited_pid_no_negative`, `..._multiple_exit`, `..._no_growth`, `..._backwards_clamped`; CI integrity check `negative_deltas=0` |
| CPU sampling interval | actual `time.monotonic()` delta per sample (`interval_s`), not hardcoded 0.3s; `interval_*_s` + `cpu_definition` recorded | `interval_median_s` in every sampler summary; definition string in `cpu_definition` |
| sampler.json overwrite | per-cell `sampler-<key>.json`; run JSON records `sampler_file`/`sampler_full` | `test_sampler_unique_file`; `check_isolation_integrity.py` asserts every run references an existing sampler file |
| Driver metadata | `geckodriver`/`msedgedriver`/`chromedriver` per browser (was "chromedriver" for Edge); driver version + `driver_exe` | `test_driver_meta_names`; per-run `browser_meta.driver` |
| Browser PID semantics | `service_pid` (driver) vs `browser_pid` (resolved child) recorded separately; sampler roots at `browser_pid`; `cpu_root_p95` labeled `sampler_root_identity` | `_resolve_browser_child_pid`; `pin_pid_origin` in every sampler summary |
| CDP trace lifecycle | split `start_chromium_trace` (before scenario) / `stop_chromium_trace` (Tracing.end → dataCollected → tracingComplete → write); real reason on failure | Edge capture cell in CI must produce `chromium-trace.json` (checked by `check_isolation_integrity.py`) |
| Phase metrics | `nav_max` (pre-FCP), `fp_max` (FCP+500ms, explicit), `initial_load_max=max(nav,fp)`, `idle_max`, interaction phases; `phase_windows` recorded | `test_phase_initial_load_derived`; per-run `initial_load_max_ms` + `phase_windows` |

## B. Experiment integrity (filled from CI)

_Pending._ Per-browser / per-variant / per-scenario valid sample counts and failure
reasons. `check_isolation_integrity.py` reports runs/ok/bad, missing samplers,
negative deltas, Edge trace, and under-sampled cells.

## C. Performance results (filled from CI)

_Pending._ Phase-split medians/p90/max/std per (browser, variant, scenario) from
`analyze_isolation.py`. The report separates:
- **initial load** (`initial_load_max` = max(nav, fp)) — the nav + post-FCP cost;
- **idle** (`idle_max`) — the page-at-rest ongoing cost (the replay auto-play);
- **interaction** (`scroll_max`/`resize_max`/…) — user-interaction cost.

## D. Causal evidence (per variant; filled from CI)

_Pending._ For each intervention: what it actually removed, before/after deltas,
whether the delta is stable across reps, possible confounders, and what it can /
cannot support.

## E. Current conclusion (filled from CI + the design evidence below)

_Provisional — the design evidence already establishes the mechanism, the numbers
confirm or refute the attribution._ The questions, and what the experiment can
answer:

1. **Is the long frame mainly the contributors DOM/table?** — B/C (hide
   `.cw-wrap`/tbody). If hiding the wall removes the long frame but E2 (replay
   stop) does not, the table dominates; if E2 removes the idle long frame but
   B/C do not, the replay dominates.
2. **Are CSS filters important?** — D (disable only confirmed filters). If D does
   not change the frame, filters are not the cause.
3. **Do observers do ongoing work?** — E1 (RO) vs E2 (IO). Design evidence: the
   replay's auto-play is **IO-gated** (`seenOnce` from the IO at replay.js:854),
   not RO-gated; so E2 is the one expected to stop the idle animation, E1 is the
   RO-layout control.
4. **Does external network do ongoing work?** — F (block avatars + analytics). The
   historical fixture is fully local except avatars/analytics, so F should be a
   null result unless analytics polling is a factor.
5. **Does replay/canvas cause ongoing work?** — G1 (hide canvas, keep scripts) vs
   G2 (block replay.json → no animation). G1 tests paint, G2 tests the whole
   replay execution path.
6. **Do FF and Edge differ in phase distribution?** — the phase-split tables per
   browser. (Run #16/#17 showed FF nav/fp-heavy, Edge idle-heavy — see the
   comparison report.)
7. **Is the root cause determined?** — only if the deltas are large, stable across
   reps, and one intervention dominates; otherwise "未确定 / undetermined".

## How the experiment answers (design evidence, not yet the numbers)

The **replay** (`contributors-replay.js`) is the only persistent-activity
candidate on the historical page: it builds a `<canvas>` stage + history canvas,
runs an ongoing rAF loop (`frame`, line 663) started by `wake()` (line 665), and
**auto-plays** after the page settles: `settle()` → `go()` → `play(true)`, where
`go()` requires `seenOnce` (set by the **IntersectionObserver** at line 854) and
`calm`. The **ResizeObserver** (line 807) calls `wake()` on size changes but does
**not** gate auto-play. Therefore:
- **E2 (IO no-op) stops auto-play** (no `seenOnce` → no `play(true)` → the rAF
  loop never starts) — the expected dominant intervention for the **idle** long
  frame.
- **E1 (RO no-op) does not stop auto-play** — it is the RO-layout control.
- **G2 (block replay.json) also stops auto-play** (no data → no animation), and
  removes the replay's script work entirely.
- **G1 (hide canvas) keeps the animation running** (paint removed, CPU/script
  kept) — isolates paint vs script.

These three (E2, G1, G2) together discriminate "replay animation" vs "replay
paint" vs "wall DOM" as the long-frame source.

## Raw results

- Artifact `magpie-isolation-results` (workflow `magpie-isolation.yml`): `iso-ff/`
  and `iso-edge/` (per-variant subdirs, run JSONs + sampler JSONs), `summary-iso-*.csv`,
  `env.json`, fixture manifests.
- The comparison run (historical vs current) is in
  `../pre-virtualization-2026-12-12/comparison-report.md`; the isolation experiment
  is the follow-up that attributes the historical long frame.

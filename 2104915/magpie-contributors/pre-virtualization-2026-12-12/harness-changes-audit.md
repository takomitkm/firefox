# Harness changes for the historical fixture (audit)

The `--fixture-dir` integration touched `magpie-contributors/diag_harness.py`.
This audit documents the changes and the **3 real defects found and fixed** while
validating the historical path locally, plus the **2026-12-15 correctness
upgrade** (browser identity, CPU tree sampling, frame phase attribution).

## What was added

1. **`--fixture-dir`** on `serve`/`run`/`matrix`/`variants`/`smoke` — overrides the
   fixture directory (default `<repo>/magpie-contributors/fixture`).
2. **`Handler.kind()` / `Handler.fixture_root()`** (classmethods) — classifies the
   fixture as `current` (has `all1.html` + `wall.json` virtualizer) or `historical`
   (no `all1.html`; `default.html` IS the full static table). Discriminator =
   `all1.html` presence.
3. **`validate_run` is kind-aware** — for the historical fixture, `page=default`
   and `page=all1` are both treated as the full-table shape. The virtualizer's
   live/static 30-row band only applies to `kind=current`. The bands are now
   **per-kind** (`EXPECT_ROWS`/`MIN_BODYH`/`MIN_DESC` keyed by kind) because the
   historical Dec-12 wall has 2688 rows (not 3545), bodyH ~305k, #wall
   descendants ~60.8k.
4. **`fixture_kind` recorded** in each run JSON and aggregate CSV column.
5. **`replay.json` location resolution** — historical fixture keeps it at
   `contributors/replay.json` (root has none); current keeps it at root.
6. **`find_browser_root` prefers headless** — see defect 2.
7. **`fixture.id` + `fixture.source_sha`** recorded in each run JSON (the fixture
   dir basename and the SHA-256 of `SHA256SUMS.json`, or the HTML fallback), so
   every run is traceable to the exact page-implementation source.

## Defects found and fixed

### Defect 1: historical `replay.json` 404 → page collapsed to 2 rows (not 3150)

**Symptom**: the first historical Edge run showed `rows=2`, `desc=70` — the full
wall never rendered, only the pre-JS static fallback. The replay never started.

**Root cause**: the historical `contributors-replay.js` fetches
`/contributors/replay.json`, but the harness `ALIASES` maps that path to root
`replay.json`. The historical fixture stores `replay.json` under `contributors/`
(root has none), so the fetch 404'd and the replay (which paints the per-person
canvases over the wall) never ran.

**Fix**: kind-aware resolution — for `kind=historical`, `/contributors/replay.json`
serves `contributors/replay.json`.

**Why it matters**: this is exactly the kind of silent-failure a frozen-fixture
harness must not have. A naive "rows in band" check passed the 30-row current
default but the historical fixture needs the replay to mount the real wall. The
`desc>=30000` floor (added earlier for exactly this reason) is what caught it.

### Defect 2: Firefox RSS sampled the user's session (7041 MB / 22 procs)

**Symptom**: every Firefox historical run reported `rss_peak_mb≈7060`,
`peak_procs=22`, `roles={root:4, content/renderer:18}` — implausible for one
headless tab (the probe showed a real headless FF tree is ~885 MB / 10 procs).

**Root cause**: `find_browser_root("firefox")` picked the **most-recently-created
non-contentproc Firefox**. With the user's interactive Firefox session running
concurrently, that was the user's newest tab's process — a 7 GB / 18-renderer tree.
Two compounding issues:
- The filter excluded `--marionette`, but a geckodriver-launched headless FF root
  **carries `--marionette`** (Selenium launches it that way), so the real test FF
  was excluded, leaving only the tiny launcher or nothing → fallback to user FF.
- Nothing preferred `-headless`; an interactive Firefox (no `-headless`) was an
  equally valid "root".

**Fix**: (a) only exclude `-contentproc` / `--type=` (not `--marionette`);
(b) prefer a `-headless`/`--headless` process; (c) among headless candidates, pick
the one with the most descendants (the main process, not the launcher).

**Result**: FF RSS is now 1027–1478 MB / 11 procs across the matrix.

**Why it matters**: this is a **measurement-validity** bug, not just a cosmetic one.
Reporting FF RSS as ~7 GB would have been a false "Firefox is a memory hog" signal,
exactly the kind of contamination this whole diagnostic is designed to avoid. The
frame/timing metrics were unaffected (they come from in-page rAF, not psutil).

### Defect 3: `property` used as class accessor → TypeError / JSON serialization

**Symptom**: the first integration run died with
`TypeError: Object of type property is not JSON serializable`.

**Root cause**: `fixture_root`/`kind` were written as `@property` but referenced as
`Handler.kind` (class, not instance). On the class, a property is the property
object itself; `Handler()` can't be instantiated (BaseHTTPRequestHandler needs
request/server args).

**Fix**: converted both to `@classmethod` and called `Handler.kind()` /
`Handler.fixture_root()` everywhere.

## 2026-12-15 correctness upgrade

The historical source was corrected from `4aa95364d7` to the actual Dec-12 HEAD
`6f4848f0c5` (see `phase1-version-identification.md`), and three measurement
correctness issues were fixed:

1. **Browser identity is explicit, never silently substituted.** `--browser` must
   be `firefox`/`chrome`/`edge`; `--binary-path` points at the exact executable;
   `launch_chrome` raises (never substitutes Edge for Chrome) when the requested
   binary is missing. Every run records `browser_meta` (kind, exe_path,
   browser_version, driver name, capabilities, launched_pid) and the aggregate
   CSV gains `browser_exe`/`browser_version`/`driver`/`launched_pid` columns. The
   `smoke` cells use `edge` (not `chrome`) to match what the matrix actually runs.
2. **CPU sampling measures the process tree correctly.** `Sampler` now follows the
   exact launched PID (`pin_pid`), computes per-interval **cumulative `cpu_times()`
   deltas** over root+descendants (children that die mid-run are still counted via
   their last sampled cumulative value), primes the first sample (no bogus 0), and
   records `cpu_p95` (tree) and `cpu_root_p95` (root only) separately. Sampling
   failures are recorded (`sample_errors`, `status`) and **never reported as 0**.
   The aggregate CSV gains `sampler_status`, `sampler_errors`, `cpu_root_p95`.
3. **Frames are attributed to phases.** Each rAF frame is tagged in-page with a
   phase (`nav` before FCP, `first-paint` = FCP+500ms, `idle`), and the scenario
   runner switches phase explicitly for `scroll`/`resize`/`tab_switch`/
   `back_forward`. The whole-scenario max is still reported (`frame_max_ms`) but is
   **never called "first-paint"**; per-phase stats (`frame_phases`, and CSV
   `fp_max_ms`/`nav_max_ms`/`idle_max_ms`/`scroll_max_ms`/`resize_max_ms`/
   `tab_switch_max_ms`/`back_forward_max_ms`) let a first-paint freeze claim be
   made only when timestamp-correlated to the nav/first-paint phase.

## Backward compatibility

Verified: current fixture with **no** `--fixture-dir` yields `kind=current`,
`rows=30` (virtualized default), `bodyH=7605`, validation OK — identical to the
pre-change harness behavior. Both fixture kinds pass the same `smoke`/`matrix`
paths; the aggregate CSV gained `fixture_kind`, `browser_*`, `sampler_*`,
`cpu_root_p95`, and `*_max_ms` columns (new runs only).


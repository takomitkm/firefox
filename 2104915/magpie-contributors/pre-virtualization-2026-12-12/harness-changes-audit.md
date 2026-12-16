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

## 2026-12-16 correctness fixes (F1–F5)

Five measurement defects were confirmed and fixed (see
`magpie-contributors/diag_harness.py`; unit tests in `tests/test_diag_harness_fixes.py`):

### F1: negative CPU delta + wrong interval

**Defect**: `_run` summed CPU deltas over `set(cur) | set(self._prev)`, so a PID
present in `_prev` but gone from `cur` (a child that exited) contributed
`0 - prev[k]` — a **negative** CPU value. The denominator was hardcoded `0.3` s
(`time.time()` wall clock), so a delayed sample inflated CPU%.

**Fix**: `_tree_cpu_delta(cur, prev)` sums over **live** PIDs only; a new PID uses
0 as its previous value; an exited PID is excluded (never negative); a backwards
counter is clamped to 0. The interval is the **actual** `time.monotonic()` delta
(`interval_s` per sample), and the definition is recorded: CPU% is the sum of
per-process `user+system` cumulative deltas over the live tree ÷ the measured
interval, and **may exceed 100%** (multi-core). The CPU a child consumes between
its last sample and exit is documented as **not observable** (bounded
underestimate, never back-filled). Summary gains `interval_*_s`, `cpu_definition`,
`negative_deltas`, `exited_pids_observed`.

### F2: sampler.json overwritten

**Defect**: `Sampler.__init__` wrote a fixed `sampler.json` per scenario dir, so
repetition/browser cells reused the same dir and **overwrote each other's raw
samples**.

**Fix**: each cell writes `sampler-<kind>-<page>-<profile>-<scenario>-<variant>-r<rep>.json`;
the run JSON records `sampler_file` + `sampler_full`, and the aggregate CSV adds
`sampler_file`. `check_isolation_integrity.py` asserts every run references a
sampler file that exists.

### F3: driver metadata / PID semantics

**Defect**: `browser_meta` wrote `{"name": "chromedriver"}` for every non-Firefox
path (Edge got "chromedriver"); `launched_pid` was `svc.process.pid` (the
**driver service** PID, not the browser); `cpu_root_p95` was ambiguous.

**Fix**: driver name is correct per browser (`geckodriver`/`msedgedriver`/
`chromedriver`); driver version + `driver_exe` recorded; `service_pid` and
`browser_pid` recorded separately (`_resolve_browser_child_pid` finds the browser
main process as the service's child matching the binary); the sampler roots at
`browser_pid` (falls back to `service_pid` only when unresolved, recorded as
`pin_pid_origin`); `cpu_root_p95` is labeled by `sampler_root_identity`
(`browser-main` vs `driver-service-fallback`).

### F4: Chromium CDP trace lifecycle

**Defect**: `capture_chromium_trace` sent `Tracing.start` then **looped waiting for
`tracingComplete` BEFORE sending `Tracing.end`** — tracing never completed, so
every Edge capture returned None (Run #17: all Edge traces failed).

**Fix**: split into `start_chromium_trace` (open ws + `Tracing.start`, before the
scenario) and `stop_chromium_trace` (send `Tracing.end`, collect
`dataCollected`, wait `tracingComplete`, write file, verify non-empty). The run
JSON records `trace_capture` or `trace_failure` with the exact reason.

### F5: phase metric definitions

**Defect**: reports used only `fp_max` (the FCP+500ms window), hiding pre-FCP long
frames; `initial_load_max` was not defined.

**Fix**: `nav_max` (before FCP), `fp_max` (FCP+500ms, explicitly NOT the full
first paint), `initial_load_max = max(nav_max, fp_max)`, `idle_max`, and each
interaction phase max are all recorded with explicit `phase_windows` definitions.
The aggregate CSV adds `nav_over100`, `initial_load_max_ms`.

## 2026-12-16 post-run fixes

### Transient cell failure: retry once

**Symptom**: run 49614037261 was 179/180 ok — a single FF cell (G1 scroll_down
r1) failed with `Timed out waiting for response to BiDi command 1` after 47.92s
(vs ~10.5s normal; the same cell passed r2–r5 and every other G1 cell passed).

**Fix**: the `isolate` loop retries a failed cell ONCE (each `run_one` launches
a fresh browser+driver, so the transient stall is not carried forward); a cell
that fails twice is a real failure. Retried cells are marked `rec['retried']=True`
and re-persisted via `_save_run_rec` so the artifact is self-documenting.

**Result**: run 49624715361 had **0 retried cells** — the transient stall did
not recur; every cell passed first attempt.

### F (Firefox) is a no-op — disclosed, not a result

**Symptom**: in the isolation run, the FF F cells recorded
`variant_note=F:bidi-FAILED:Message: invalid argument: Expected "phases" values
to be one of authRequired,beforeRequestSent,responseStarted, got req...`.

**Root cause**: the Selenium BiDi client's `network.add_intercept(phases=[...])`
enum does not accept `"request"` for Firefox (only `authRequired`,
`beforeRequestSent`, `responseStarted`), so the FF external-network block was
rejected at call time. F is a **no-op on Firefox**; the FF F cells are a
baseline re-run.

**Disclosure**: recorded in the run JSONs (`variant_note`), disclosed in the
isolation report §D. The conclusion "external network is not the driver" rests
on the Edge F (which worked, `F:cdp-setBlockedURLs(6)`) and on the design fact
that the fixture is fully local except avatar images. Not re-run — the
experiment's conclusion does not hinge on F.

## Backward compatibility

Verified: current fixture with **no** `--fixture-dir` yields `kind=current`,
`rows=30` (virtualized default), `bodyH=7605`, validation OK — identical to the
pre-change harness behavior. Both fixture kinds pass the same `smoke`/`matrix`
paths; the aggregate CSV gained `fixture_kind`, `browser_*`, `sampler_*`,
`cpu_root_p95`, and `*_max_ms` columns (new runs only).


## 2026-12-16 v2 (layout isolation) fixes

The v1 isolation run (49624715361) over-attributed the FF-nav and Edge-idle
frames because its layout variants never ran and its CSS/network interventions
applied after navigation. v2 (run 49679334892) fixes:

1. **CSS variants injected server-side, before parse/layout**
   (`inject_css_into_html` inserts a `<style>` before `</head>`; original/injected
   SHA-256 + offset + `present_before_parse` recorded in `Handler.injections` and
   each run JSON). B/C = `visibility:hidden` (paint only, layout kept); B2/C2 =
   `display:none` (layout removed); C2G2 adds the G2 replay block. On-disk
   fixture never modified; computed effect verified via `collect_effective_state`
   + `variant_effective_ok` (a variant whose style didn't take is INVALID).
   Verified all CSS variants keep rows=2688/desc=60801 (DOM intact) while bodyH
   drops (A 305327 → B2 2497 / C2 224877) — parse/DOM vs layout separated.
2. **F (network) armed BEFORE navigation** (`arm_network_block`): Chromium CDP
   `Network.setBlockedURLs`; Firefox high-level BiDi `network.add_request_handler(cb)`
   with `Request.fail()` (Selenium 4.55 `InterceptPhase` has no `"request"` phase —
   v1's `add_intercept(phases=["request"])` was rejected → no-op). Request counters
   + in-page external-resource evidence recorded for A and F. NOT in the v2 matrix
   (layout/replay factors only); needs a separate validated network run.
3. **Edge CDP trace** now reads debuggerAddress from `ms:edgeOptions`/`msedge`/
   `goog:chromeOptions`/`se:cdp` (+ `--remote-debugging-port=0` and
   DevToolsActivePort fallback), with `--remote-allow-origins=*` (Chromium ≥111
   rejects the ws handshake otherwise — local smoke caught a 403 and fixed it).
   `stop_chromium_trace` verifies `tracingComplete` and records end metadata.
   v2 captured 4 valid traces (A/G2/B2/C2 × open); A/open 1311 ms RunTask with
   268/129 ms Layout events.
4. **FF profile** is written at browser SHUTDOWN (`MOZ_PROFILER_SHUTDOWN`); the
   check moved into `finally` AFTER `d.quit()` (v1 checked before → always None).
   v2 captured 4 parseable profiles (34–65 MB).
5. **Edge driver version** from `msedge.msedgedriverVersion` (was null).
6. **`_tree_cpu_delta`** clamps per-PID before summing (a backwards PID no longer
   cancels other PIDs' valid CPU); 2 new unit tests.
7. **Integrity checker rewritten fail-hard and parameterized**: exact per-cell
   matrix from `--browsers/--variants/--scenarios/--reps`; duplicate keys;
   validation.ok; sampler existence/parse/uniqueness/non-empty; negative delta +
   interval sanity; required Edge trace / FF profile on capture cells; CSS
   effective state. 16 unit tests cover every failure path. v2 result:
   280 runs ok / 0 bad / 0 problems.
8. **Analyzer** adds a layout-isolation view (B/B2, C/C2 paint-vs-layout) and
   per-rep raw values; `analyze_trace.py` reports engine events + long tasks.

# Magpie Contributors Harness Audit

Audit of `magpie-contributors/diag_harness.py` at `2277b740` (2026-12-15).

## Purpose

One harness, pure stdlib + selenium + psutil, that:
- serves the frozen fixture (live = wall.json 200, static = wall.json 404) with a
  `/healthz` endpoint and per-request network log;
- drives Firefox (Gecko, via WebDriver BiDi) and Chromium/Edge (Blink, via CDP);
- runs the 9-scenario matrix (open/refresh/idle10s/scroll_down/scroll_up/
  scroll_10x/resize/tab_switch/back_forward) and the `cw-wrap` variants
  A/B/C/D3/E1/E2 (at this commit — re-lettered 2026-12-16 for the isolation
  experiment to A/B/C/D/E1/E2/F/G1/G2; see `isolation-experiment.md`);
- records wall-clock, Navigation Timing, FCP, rAF frame deltas, Long-Task entries
  (where supported), DOM shape, psutil root-browser CPU/RSS, optional Firefox
  startup profile / Chromium trace;
- **fails the exit code** if a run's page didn't load / instrumentation is
  missing / DOM shape is wrong — so a bad run turns into a red CI job instead of
  silently recording garbage.

## Instrumentation correctness

### Preload composition (the E1 fix)

`PIN_FF`/`SRC_CHROME` inject the instrumentation as a **document-start** preload
(FF BiDi `script.pin`, Chromium `Page.addScriptToEvaluateOnNewDocument`). The
instrumentation records `window.__diag` (t0, frames, longtasks, marks,
observer-registration counters) and starts a rAF loop.

**Original bug**: the E1 preload *replaced* the instrumentation preload entirely
(`E1_PRELOAD_FF` was a standalone script), so E1 runs had no `__diag` and always
failed validation ("instrumentation preload not present", "zero rAF samples").

**Fix**: E1 composes the observer no-op **and** the instrumentation in ONE
document-start script (`_E1_OBSERVER_NOOP` + `_INST_BODY`), so `__diag` exists
and `__diag.observers.*` count how many registrations survived the no-op. Verified
locally: E1 run has `diagE1=true`, `observers={io,mo,ro}` counted, rows=5 (the
no-op changes wall.js height measurement), validation passes.

### Long-Task supported vs zero

`lt_supported` (API didn't throw) is distinguished from
`lt_supported_by_browser` (`PerformanceObserver.supportedEntryTypes` contains
`longtask`). Firefox 162 does **not** list `longtask`, so its `frames.max_ms` is
the authoritative long-task proxy; Edge/Chrome do. `longtask_stats` returns
`unsupported` / `supported-zero` / `supported` so "not supported" is never
confused with "supported but zero entries".

### DOM-shape acceptance (mode-aware, scenario-aware)

Row count is **not** a single number:
- **live default** (wall.json 200): wall.js virtualizes → 2-3 rows mounted in a
  tall spacer (bodyH ~408k); scrolling mounts 10-13; bfcache back/forward
  re-renders the 30-row static table (bodyH ~7.6k).
- **static default** (wall.json 404): full 30-row static table (bodyH ~7.6k).
- **all1**: full 3545-row table regardless of mode.

So `EXPECT_ROWS` is keyed `{page: {live, static}}` and `validate_run` uses the
right band. For `default`, rows is a **measurement** (the band is wide 1-45 to
allow scroll/bfcache variation); for `all1` it's a **gate** (3000-4000). The
blank/error-page floor is `bodyH` + `#wall *` descendants.

Variants B/C intentionally hide/empty the wall (that IS the signal), so they are
**exempt** from the bodyH/desc floor.

### E2 browser-side network block (re-lettered to F in 2026-12-16)

**Original bug**: E2 set `window.posthog=undefined` and relied on the fixture
server's Host-header block — but avatars are direct external URLs fetched by the
browser, which the local server can never see. `external: 0` was recorded even
with 2360 avatars in the DOM.

**Fix**: E2 now blocks at the network layer (renamed variant **F** in the
2026-12-16 isolation experiment, where E2 is the IntersectionObserver no-op):
- Chromium: CDP `Network.enable` + `Network.setBlockedURLs` for all
  `E2_BLOCKED_HOSTS` (proven: `variant_note="F:cdp-setBlockedURLs(6)"`).
- Firefox: BiDi `network.addIntercept(phases=["request"], url_patterns=[...])`.

`E2_BLOCKED_HOSTS` broadened to every host the fixture actually fetches
(`avatars.githubusercontent.com`, `pbs.twimg.com`, posthog endpoints,
`static.cloudflareinsights.com`), not just `us.posthog.com`. A browser-side
`avatarBlocked` metric (blocked/external imgs) is recorded as evidence; it
discriminates A vs E2 when the runner has network, and is recorded regardless.

### Server lifecycle

`run`/`matrix`/`variants`/`smoke` each start their own `ThreadingHTTPServer` on
`--port`, apply `--static`/`--block-external` in-process, and `check_health()`
before any run. `serve` (external) is only for manual inspection. The `run`
subcommand previously depended on an external `serve`; that's fixed.

### Per-run sampler

Each run writes `out/<scenario>/sampler.json` (browser process-tree CPU/RSS
at 300 ms, bounded to 500 samples) and `run-<key>.json` under `out/<scenario>/`.
The sampler resolves the root browser PID by name (skipping `-contentproc`,
`--type=`, `--marionette`) so it samples the browser root, not a renderer.

**2026-12-15 correctness upgrade** (see `pre-virtualization-2026-12-12/harness-changes-audit.md`):
- the sampler follows the **exact launched PID** (`pin_pid` from the driver
  Service), never another instance;
- CPU is measured as **cumulative `cpu_times()` deltas** over root+descendants
  (children that die mid-run are still counted via their last sampled value);
  the first sample is primed (no bogus 0); `cpu_p95` (tree) vs `cpu_root_p95`
  (root) are separate; failures are recorded (`sample_errors`, `status`), never
  reported as 0;
- each rAF frame is **phase-attributed** (nav / first-paint / idle / interaction)
  and `frame_phases` + per-phase max columns let a first-paint freeze claim be
  made only when timestamp-correlated — the whole-scenario `frame_max_ms` is
  never called "first-paint".

## Profiler / trace capture

- Firefox: `MOZ_PROFILER_STARTUP` env set only for the capture run; the shutdown
  dump is written to `out/<scenario>/profile.json`; the run JSON records
  filename + bytes + SHA-256 (+ `parseable` = size > 1000).
- Chromium: best-effort CDP `Tracing.start` (devtools.timeline categories),
  `Tracing.dataCollected` + `tracingComplete`, written to
  `chromium-trace.json`; run JSON records filename + bytes + SHA-256 + event
  count. If no trace is captured, `trace_failure` is recorded (not silent).

## Local validation

Edge 159 + Firefox 162 on this machine:
- 9-scenario matrix × 1 (Edge default live) → 9/9 ok.
- all1 matrix × 1 (Edge live) → 9/9 ok.
- variants A/B/C/D3/E1/E2 × 1 (Edge default live) → 6/6 ok.
- variants × 1 (FF default live) → 5/5 ok.
- 8-run smoke (FF+Edge × default/all1 × open × 2, alternating) → 8/8 ok.
- ruff + py_precheck clean; precheck_workflows PASS.

## Known measurement limits

- Firefox 162 has no `longtask` entryType → its long-task signal is
  `frames.max_ms` (proxy), not the Long-Task API.
- `avatarBlocked` only discriminates A vs E2 when the runner has network access;
  on a network-isolated host both show the same (all avatars fail to load).
- `capture_chromium_trace` needs the debugger address from capabilities; if
  unavailable it returns None and records `trace_failure` (best-effort).

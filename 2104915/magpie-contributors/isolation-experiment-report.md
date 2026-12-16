# Isolation experiment report — Magpie contributors historical page (2026-12-16)

This report covers two runs:

- **v2 (this round, current)** — the **layout-isolation** run, artifact
  `magpie-layout-isolation-results`. **Status: results pending the v2 CI run.**
  v2 corrects the v1 design defects (§A) and actually measures the paint-vs-layout
  question. The v2 sections (A–F below) carry the corrected design + integrity +
  results; the numeric tables are filled from the v2 artifact once it completes.
- **v1 (previous round, preserved as an appendix)** — run **49624715361**
  (commit `f048ed3`, artifact `magpie-isolation-results` id 16926903516). Its
  **Firefox-idle = replay** conclusion stands (the IO/RO/canvas/replay.json
  variants were all applied document-start, so they are valid); its **FF-nav** and
  **Edge-idle** attributions were **over-stated** for the reasons in §A and are
  corrected here. The full v1 tables are preserved unchanged at the bottom
  ("Appendix — v1 run") so no prior data is lost.

## A. Previous experiment (v1) limitations — why a corrected round was needed

v1 (run 49624715361) had seven design/measurement defects that limited what it
could conclude about **layout** and the **navigation** / **Edge-idle** frames. All
are fixed in the v2 harness (§B); none change the v1 FF-idle=replay result.

1. **B2/C2 never ran.** v1's matrix was `A,B,C,D,E1,E2,F,G1,G2`; the `display:none`
   variants (`B2`, `C2`) were defined but not in the list. So v1 only removed
   **paint** (B/C use `visibility:hidden`, which **keeps layout**). v1's report
   said *"C (wall layout removed)"* and *"not the wall layout"* — **unsupported**:
   no layout-removal variant was measured. **There is no v1 evidence that the
   full table's layout cost was excluded.**
2. **CSS variants applied AFTER navigation.** v1's `run_one` did
   `d.get(page_url); ...; apply_variant(...)`. B/C/D/G1 and F (the CDP/BiDi arm)
   all ran **after** first parse + first layout, so they **cannot** affect the
   pre-FCP cost. v1 therefore could not use them to exclude any parse/layout/paint
   stage of the **nav** frame.
3. **Three cost classes conflated.** HTML parse + DOM construction, style
   recalc + layout, and paint/compositing are **distinct**. `display:none`
   removes layout but **still parses the HTML and builds the DOM**. v1 treated one
   CSS tweak as if it excluded all three. v2 separates them (B/C paint, B2/C2
   layout-with-DOM, and a further parse/DOM variant only if B2/C2 show layout
   matters).
4. **Firefox F was a no-op.** Selenium 4.55's BiDi `InterceptPhase` enum is
   `{AUTHREQUIRED, BEFOREREQUESTSENT, RESPONSESTARTED}` — there is **no `"request"`
   phase**, so v1's `add_intercept(phases=["request"])` was **rejected**. v1's
   "external network not the driver" rests only on Edge. v2 fixes this with the
   high-level `add_request_handler(cb)` whose callback calls `Request.fail()`
   (verified against the installed Selenium 4.55 API).
5. **F was armed after navigation** (post-load), so even the working Edge path
   could not block the initial-load avatar requests. v2 arms it **before** `d.get`.
6. **No valid Edge CDP trace.** v1 recorded
   `trace_failure=no debuggerAddress in capabilities` — it only looked at
   `goog:chromeOptions` (Chrome), not `ms:edgeOptions` (Edge). So v1 had **no
   engine-side call path** for the Edge idle frame. v2 extracts Edge-aware
   addresses + a `--remote-debugging-port`/DevToolsActivePort fallback, and the
   integrity checker now **fails hard** if a required capture is missing/invalid.
7. **Integrity checker was not fail-hard on the above.** v1's checker passed a run
   with a failed trace and did not check per-cell matrix completeness, validation,
   sampler uniqueness/validity, or variant effectiveness — it printed those as
   informational. v2's checker (§B) fails non-zero on any of them.

**Net effect on v1 conclusions:** the FF **idle** = replay finding is **unchanged**
(document-start variants, valid). The FF **nav** and Edge **idle** conclusions are
**downgraded to "undetermined"** — v1 never tested layout removal at the right
time and never captured a trace. See §F for the corrected verdicts.

## B. v2 corrected experiment

**Matrix**: variants `A,B,C,B2,C2,G2,C2G2` (v2), scenarios `open,idle10s,
scroll_down,resize`, **5 reps**, FF 162 + Edge, interleaved (rep-outer), on
`fixture-dec12` (source SHA recorded per run — never the old 3150-row fixture).
7 variants × 4 scenarios × 5 reps × 2 browsers = **280 runs**.

**Intervention timing (the key correction):**

| Variant | Intervention | When applied | Verifies |
|---|---|---|---|
| A | none | — | baseline, identical to canonical fixture |
| B | `.cw-wrap{visibility:hidden}` | **server HTML `<head>` inject (before parse)** | wall **paint** |
| C | `tbody{visibility:hidden}` | before parse | table **paint** |
| B2 | `.cw-wrap{display:none}` | before parse | wrapper **layout** (DOM still built) |
| C2 | `tbody{display:none}` | before parse | table-body **layout** (DOM still built) |
| G2 | block `/contributors/replay.json` | document-start preload | **replay execution** |
| C2G2 | C2 + G2 | before parse + preload | layout-removed table **and** no replay (interaction) |
| F | external network block | **browser-side, before `d.get()`** | external avatars/analytics |

**Integrity (v2, fail-hard)**: the checker re-derives the expected matrix from
`--variants/--scenarios/--reps` and fails non-zero on any missing cell, failed
`validation.ok`, shared/missing/unparseable sampler, negative CPU delta, bad
interval, missing/invalid Edge trace or FF profile on a capture cell, or a CSS
variant whose **computed effective state did not take** (`effective_ok` + injected
`<style>` marker present). Capture cells: `A/open, G2/open, B2/open, C2/open` per
browser (baseline + every key layout intervention), so the Edge trace and FF
profile are actual acceptance conditions.

## C. v2 integrity (pending the v2 CI run)

_Pending._ The fail-hard `check_isolation_integrity.py` output: per-cell run
counts, validation, sampler integrity, negative CPU, Edge trace + FF profile
presence/validity, CSS computed-effect per variant, Edge/FF driver versions,
fixture source SHA.

## D. v2 phase results (pending the v2 CI run)

_Pending._ Phase-split medians + p90 + max + std + per-rep raw per
`(browser, variant, scenario)`, with the dedicated **layout-isolation view**
(A vs B vs B2, A vs C vs C2). Four quantities are kept **separate**: DOM/HTML size
(rows/descendants), nav (pre-FCP), post-FCP idle, interaction.

## E. v2 causal evidence (pending the v2 CI run)

_Pending._ For each intervention: what it actually removed (verified by computed
style / canvas / request counters), before→after deltas, cross-rep stability,
confounders, and what it can/cannot support. The decisive comparisons:

- **FF**: A vs G2 (replay → idle/nav), A vs B2 (wrapper layout), A vs C2 (table
  layout), A vs C2G2 (interaction), B/C vs B2/C2 (paint vs layout).
- **Edge**: same grid; specifically whether the ~580 ms idle frame drops under
  B2/C2 (layout) — if it does, the prior "fixed Blink cost" reading is wrong; if
  it does not **and** the Edge CDP trace shows no Layout/Style task in the frame,
  then a renderer idle task is supported (with the trace as evidence).
- If B2/C2 still don't localize the cause, attribute via the (now valid) Edge CDP
  trace / FF profiler — do **not** default to "fixed engine cost".

## F. Final conclusion (v1 corrected; v2 pending)

**Established by v1 (valid, unchanged):**

- **FF idle long frame = the contributors-replay auto-play animation.** E2 (IO
  no-op) and G2 (replay block) remove it (78/168 → 36–47 ms); E1 (RO no-op) and
  G1 (canvas hide) do not. Document-start interventions → valid; tight per-rep
  spread.

**Downgraded from v1 (over-attributed):**

- **FF nav frame**: v1's "not any page-content feature / fixed load cost" is
  **unsupported**. The only valid pre-nav v1 intervention was G2, which shows
  **the replay data path is not the sole cause** of the FF nav frame. Layout
  (B2/C2) was **never tested** at pre-parse timing. **Status: undetermined** —
  parse/DOM vs style vs layout vs paint of the 2688-row table not separated.
- **Edge idle frame**: v1's "fixed Blink/renderer cost of the large DOM" is
  **unsupported**. v1 did not remove the table layout (C was `visibility:hidden`)
  and captured **no valid Edge trace**. What v1 actually shows: the Edge idle
  frame is **invariant to replay suppression and paint-only hiding**, with
  **layout cost and engine-side cause unresolved**.

**To be decided by v2**: whether removing the table's **layout** (B2/C2, at parse
time) changes the FF nav and Edge idle frames; and — via the now-valid Edge CDP
trace / FF profiler — whether the residual frame is a Blink/Gecko layout vs a
non-DOM renderer task. **If v2 still cannot localize the root cause, it reports
"undetermined" — it does not manufacture a deterministic conclusion.**

---

# Appendix — v1 run (49624715361), preserved

## A. Harness fix record

| Problem | Fix | Test / CI evidence |
|---|---|---|
| Negative CPU delta | `_tree_cpu_delta` sums over **live** PIDs only; exited PIDs excluded (never negative); new PIDs use 0; backwards counter clamped | `test_tree_cpu_delta_exited_pid_no_negative`, `..._multiple_exit`, `..._no_growth`, `..._backwards_clamped`; CI integrity check `negative_delta_cells=0` |
| CPU sampling interval | actual `time.monotonic()` delta per sample (`interval_s`), not hardcoded 0.3s; `interval_*_s` + `cpu_definition` recorded | `interval_median_s` in every sampler summary; definition string in `cpu_definition` |
| sampler.json overwrite | per-cell `sampler-<key>.json`; run JSON records `sampler_file`/`sampler_full` | `test_sampler_unique_file`; `check_isolation_integrity.py` asserts every run references an existing sampler file (0 missing) |
| Driver metadata | `geckodriver`/`msedgedriver`/`chromedriver` per browser (was "chromedriver" for Edge); driver version + `driver_exe` | `test_driver_meta_names`; per-run `browser_meta.driver` |
| Browser PID semantics | `service_pid` (driver) vs `browser_pid` (resolved child) recorded separately; sampler roots at `browser_pid`; `cpu_root_p95` labeled `sampler_root_identity` | `_resolve_browser_child_pid`; `pin_pid_origin` in every sampler summary |
| CDP trace lifecycle | split `start_chromium_trace` (before scenario) / `stop_chromium_trace` (Tracing.end → dataCollected → tracingComplete → write); real reason on failure | Edge capture cell records `trace_failure=no debuggerAddress in capabilities` (best-effort; **recorded, not silent**) |
| Phase metrics | `nav_max` (pre-FCP), `fp_max` (FCP+500ms, explicit), `initial_load_max=max(nav,fp)`, `idle_max`, interaction phases; `phase_windows` recorded | `test_phase_initial_load_derived`; per-run `initial_load_max_ms` + `phase_windows` |
| Transient cell failure | `isolate` loop retries a failed cell ONCE (fresh browser+driver each `run_one`); retried cells marked `rec['retried']=True` and re-persisted | `test_save_run_rec_rewrites_same_path`, `test_save_run_rec_never_raises`; **0 retried cells in this run** (the retry was not needed — the first run's G1 scroll_down r1 BiDi stall did not recur) |

## B. Experiment integrity

From `check_isolation_integrity.py` on the downloaded artifact:

- **360 runs, 360 ok, 0 bad** (2 browsers × 9 variants × 4 scenarios × 5 reps = 360).
- **All 72 cells fully sampled** (5 valid reps each); no cell under-sampled.
- **0 negative CPU deltas** (the F1 fix held); **0 missing sampler files** (360
  sampler files present; the F2 per-cell naming held).
- **0 retried cells** — the transient BiDi stall from run 49614037261 did not
  recur; every cell passed first attempt.
- **Validation**: every run `validation.ok=true` (rows=2688, bodyH in band,
  instrumentation present).
- **Variant mechanisms verified in-page**:
  - G2: `replay.canvas=false` (replay.json blocked → no canvas created) — the
    G2 intervention is real.
  - G1: `replay.canvas=true` (canvas hidden by CSS, still created) — the G1
    intervention keeps the animation, only removes paint.
  - E1/E2: observer registrations counted on the no-op stubs (io=3/mo=1/ro=2 for
    A, E1, E2; the stubs accept and count but do nothing) — the no-op is active.
  - B/C/D: `variant_note` records the exact CSS injected (B/C/D/G1 all
    `css-injected`; E1/E2/G2 `preload`).
  - F (Edge): `F:cdp-setBlockedURLs(6)` — the external block was ARMED on Edge.
  - **F (Firefox): `F:bidi-FAILED:...Expected "phases" values to be one of
    authRequired,beforeRequestSent,responseStarted`** — the FF BiDi
    `network.addIntercept` call was REJECTED (the Selenium BiDi client's
    `phases` enum does not include `"request"`). **F is a NO-OP on Firefox.**
    The FF F cells are effectively a baseline re-run. This is disclosed in §D.

## C. Performance results

Medians over 5 reps. `nav` = worst frame before FCP; `fp` = worst frame in
[FCP, FCP+500ms]; `initial_load = max(nav, fp)`; `idle` = worst frame after
FCP+500ms; `inter` = worst interaction-phase frame; `whole` = worst frame in the
scenario. `n=5` per cell. (Full per-rep values in the raw run JSONs; the A→X
delta view and the per-rep spreads are in the analysis output.)

### Firefox 162 — phase-split medians (ms)

| scenario | var | nav | fp | il | idle | inter | whole | cpu95 | rss |
|---|---|---|---|---|---|---|---|---|---|
| open | A | 335 | 118 | 335 | 78 | — | 335 | 375 | 1207 |
| open | B | 411 | 112 | 411 | 287 | — | 411 | 361 | 1248 |
| open | C | 325 | 103 | 325 | 321 | — | 375 | 391 | 1255 |
| open | D | 230 | 117 | 230 | 165 | — | 230 | 376 | 1240 |
| open | E1 | 320 | 83 | 320 | 171 | — | 320 | 449 | 1206 |
| open | E2 | 237 | 118 | 237 | **47** | — | 237 | 295 | 1143 |
| open | F | 341 | 108 | 341 | 101 | — | 341 | 380 | 1226 |
| open | G1 | 392 | 102 | 392 | 108 | — | 392 | 362 | 1221 |
| open | G2 | 279 | 135 | 279 | **43** | — | 279 | 275 | 1120 |
| idle10s | A | 229 | 97 | 229 | 168 | — | 229 | 366 | 1324 |
| idle10s | B | 270 | 101 | 270 | 266 | — | 298 | 343 | 1324 |
| idle10s | C | 164 | 74 | 164 | 278 | — | 278 | 357 | 1346 |
| idle10s | D | 220 | 92 | 220 | 208 | — | 227 | 386 | 1343 |
| idle10s | E1 | 235 | 105 | 235 | 168 | — | 235 | 346 | 1399 |
| idle10s | E2 | 405 | 119 | 405 | **36** | — | 405 | 258 | 1159 |
| idle10s | F | 302 | 72 | 302 | 222 | — | 302 | 349 | 1381 |
| idle10s | G1 | 256 | 116 | 256 | 220 | — | 278 | 358 | 1322 |
| idle10s | G2 | 304 | 147 | 304 | **33** | — | 304 | 240 | 1121 |
| scroll_down | A | 311 | 108 | 311 | 72 | 72 | 311 | 414 | 1250 |
| scroll_down | B | 308 | 89 | 308 | 280 | 59 | 308 | 358 | 1264 |
| scroll_down | C | 376 | 119 | 376 | 313 | 86 | 376 | 370 | 1285 |
| scroll_down | D | 268 | 132 | 268 | 161 | 83 | 268 | 376 | 1296 |
| scroll_down | E1 | 381 | 99 | 381 | 80 | 46 | 381 | 376 | 1259 |
| scroll_down | E2 | 324 | 147 | 324 | **49** | 39 | 324 | 306 | 1186 |
| scroll_down | F | 230 | 127 | 230 | 54 | 100 | 230 | 370 | 1245 |
| scroll_down | G1 | 296 | 95 | 296 | 207 | 73 | 296 | 372 | 1269 |
| scroll_down | G2 | 268 | 183 | 268 | **44** | 49 | 268 | 310 | 1122 |
| resize | A | 325 | 110 | 325 | 99 | 288 | 325 | 478 | 1244 |
| resize | B | 228 | 86 | 228 | 273 | 280 | 287 | 404 | 1247 |
| resize | C | 301 | 179 | 301 | 303 | 255 | 324 | 442 | 1258 |
| resize | D | 337 | 113 | 337 | 46 | 305 | 358 | 381 | 1244 |
| resize | E1 | 229 | 107 | 229 | 132 | 259 | 259 | 417 | 1252 |
| resize | E2 | 328 | 147 | 328 | **39** | 243 | 328 | 314 | 1143 |
| resize | F | 334 | 85 | 334 | 51 | 284 | 334 | 381 | 1263 |
| resize | G1 | 216 | 101 | 221 | 111 | 287 | 302 | 396 | 1219 |
| resize | G2 | 281 | 142 | 281 | **37** | 264 | 281 | 305 | 1104 |

### Edge — phase-split medians (ms)

| scenario | var | nav | fp | il | idle | inter | whole | cpu95 | rss |
|---|---|---|---|---|---|---|---|---|---|
| open | A | 74 | 73 | 74 | **593** | — | 593 | 210 | 658 |
| open | B | 72 | 73 | 75 | 586 | — | 586 | 176 | 676 |
| open | C | 74 | 71 | 74 | 604 | — | 604 | 195 | 672 |
| open | D | 97 | 75 | 97 | 592 | — | 592 | 216 | 676 |
| open | E1 | 71 | 75 | 78 | 604 | — | 604 | 176 | 672 |
| open | E2 | 76 | 74 | 81 | 593 | — | 593 | 180 | 603 |
| open | F | 71 | 72 | 78 | 582 | — | 582 | 195 | 616 |
| open | G1 | 71 | 74 | 77 | 585 | — | 585 | 190 | 672 |
| open | G2 | 72 | 46 | 72 | 579 | — | 579 | 163 | 529 |
| idle10s | A | 73 | 77 | 81 | **586** | — | 586 | 163 | 855 |
| idle10s | B | 79 | 72 | 79 | 604 | — | 604 | 164 | 870 |
| idle10s | C | 98 | 72 | 98 | 587 | — | 587 | 162 | 858 |
| idle10s | D | 71 | 74 | 74 | 591 | — | 591 | 165 | 856 |
| idle10s | E1 | 97 | 74 | 97 | 587 | — | 587 | 150 | 857 |
| idle10s | E2 | 72 | 72 | 72 | 587 | — | 587 | 116 | 654 |
| idle10s | F | 72 | 75 | 75 | 584 | — | 584 | 155 | 686 |
| idle10s | G1 | 70 | 71 | 72 | 588 | — | 588 | 163 | 859 |
| idle10s | G2 | 70 | 43 | 70 | 576 | — | 576 | 116 | 607 |
| scroll_down | A | 70 | 73 | 79 | **593** | 25 | 593 | 190 | 686 |
| scroll_down | B | 79 | 74 | 79 | 591 | 28 | 591 | 190 | 690 |
| scroll_down | C | 71 | 74 | 74 | 645 | 28 | 645 | 185 | 681 |
| scroll_down | D | 93 | 76 | 93 | 589 | 24 | 589 | 200 | 686 |
| scroll_down | E1 | 99 | 73 | 99 | 585 | 20 | 585 | 169 | 673 |
| scroll_down | E2 | 71 | 74 | 74 | 587 | 22 | 587 | 173 | 619 |
| scroll_down | F | 72 | 72 | 78 | 598 | 22 | 598 | 195 | 626 |
| scroll_down | G1 | 90 | 74 | 90 | 586 | 26 | 586 | 184 | 687 |
| scroll_down | G2 | 70 | 50 | 70 | 576 | 24 | 576 | 158 | 568 |
| resize | A | 99 | 73 | 99 | **585** | 43 | 585 | 195 | 711 |
| resize | B | 70 | 78 | 78 | 590 | 48 | 590 | 174 | 689 |
| resize | C | 72 | 74 | 74 | 588 | 51 | 588 | 179 | 706 |
| resize | D | 75 | 74 | 75 | 584 | 46 | 584 | 185 | 707 |
| resize | E1 | 76 | 73 | 76 | 593 | 47 | 593 | 185 | 704 |
| resize | E2 | 70 | 74 | 75 | 584 | 42 | 584 | 190 | 641 |
| resize | F | 71 | 73 | 77 | 588 | 43 | 588 | 180 | 654 |
| resize | G1 | 72 | 76 | 76 | 589 | 45 | 589 | 184 | 690 |
| resize | G2 | 78 | 45 | 78 | 580 | 47 | 580 | 170 | 595 |

## D. Causal evidence (per variant)

The decisive comparison is **A (baseline) vs the intervention**, on the phase the
variant targets. All deltas are median over 5 reps.

### The FF idle long frame is the Replay's auto-play animation

FF `idle_max` (open / idle10s): A **78 / 168** → **E2 (IO no-op) 47 / 36** →
**G2 (block replay.json) 43 / 33**. The idle long frame is **removed ~2–5×** by
E2 and G2, and the per-rep spread is tight (G2 open: 33–48 ms, all 5 reps ≤ 48
ms). This matches the design prediction exactly: the replay's auto-play is
IO-gated (`seenOnce` from the IntersectionObserver at replay.js:854 → `go()` →
`play(true)` → rAF loop). **E2 (IO no-op) stops auto-play; G2 (no replay data)
removes the whole execution path.**

- **E1 (RO no-op) does NOT remove it** (FF idle 171 / 168 — same as A). The RO
  does not gate auto-play (it only calls `wake()` on size change). This is the
  control that shows the E2 effect is specifically the IO gate, not "any
  observer".
- **G1 (hide canvas) does NOT remove it** (FF idle 108 / 220). The animation
  keeps running; only paint is removed. So the idle long frame is the **replay
  script/animation loop**, not its paint.
- **B/C (hide the wall) make idle WORSE** (FF idle 287 / 266 and 321 / 278). The
  replay keeps running; hiding the wall (paint only; layout retained) leaves the
  animation to run over a hidden wall. **Caveat: v1 applied B/C/D/F/G1 CSS via JS
  AFTER navigation** (`d.get(); ...; apply_variant()`), so they are only valid for
  the idle/interaction phases, NOT the pre-FCP nav phase (see §A.2).

**Conclusion (FF idle)**: FF's **idle** long frame is the **contributors-replay
auto-play animation loop** — E2/G2 (both document-start, so valid) remove it,
E1/G1 don't. This is the one attribution v1 fully supports.

### The FF nav long frame — v1 could NOT attribute it (design defect)

FF `nav_max` (open): A 335, E2 237, G2 279, B 411, C 325, D 230, F 341, G1 392.

This is **NOT** sound evidence that the nav freeze is unfixable or "a fixed load
cost". Two of the variants were applied at document-start (E2, G2); the rest
(B/C/D/F/G1) were applied **after navigation** and therefore **cannot remove any
pre-FCP cost** — their nav_max ≈ A's nav_max is expected, not a finding. The only
legitimately pre-navigation intervention was **G2** (block replay.json): it leaves
nav at 237–405 ms, which shows **the replay data path is not the sole cause of the
FF nav frame** — nothing more.

**v1 did NOT run B2/C2** (`display:none`), so the large table's **layout** cost
was never tested for the nav frame. The v1 claim "the nav freeze is NOT any
page-content feature" is **unsupported**; the correct v1 conclusion is: *the FF
nav frame is not the replay data path, and its attribution to parse / DOM /
style / layout remains UNDETERMINED because the layout variants did not run and
the CSS variants ran too late.* (v2 tests this with server-side pre-parse B/C/B2/C2.)

### The Edge idle long frame is invariant to the TESTED interventions

Edge `idle_max` (open / idle10s / scroll_down / resize): A **593 / 586 / 593 /
585** → G2 (replay fully gone, canvas absent) **579 / 576 / 576 / 580**. B (wall
paint hidden, layout KEPT) 586 / 604 / 591 / 590. C (tbody paint hidden, layout
KEPT — **not** layout removal) 604 / 587 / 645 / 588. D (filters) 592 / 591 / 589
/ 584. E2 (IO no-op) 593 / 587 / 587 / 584. F (external blocked, Edge CDP armed)
582 / 584 / 598 / 588. G1 (canvas hidden) 585 / 588 / 586 / 589.

**Every intervention v1 tested leaves the Edge idle long frame at 576–645 ms.**
So it is not the replay (G2/E2), not the wall *paint* (B), not the filters (D),
not external network (F), not the canvas paint (G1). But **v1 never removed the
table's LAYOUT** (C is `visibility:hidden`, keeps layout; B2/C2 `display:none`
did not run), so the large-table **layout** cost is **not excluded**. The honest
v1 conclusion: *the Edge idle frame is invariant to the tested interventions
(including replay suppression), but the layout cost and the engine-side cause
remain UNRESOLVED — no valid Edge CDP trace was captured to attribute it.*
(The comparison report established Edge pays at idle, not nav — nav is 70–99 ms,
clean.)

### F (external network) — no signal, with a Firefox caveat

- **Edge**: F was ARMED (`F:cdp-setBlockedURLs(6)`, 6 hosts). Edge idle 582–598
  ms vs A 585–593 — **no change**. External avatar/analytics requests are not
  the Edge idle driver.
- **Firefox**: F was **NOT armed** — the FF BiDi `network.addIntercept` call was
  rejected (`Expected "phases" values to be one of authRequired,
  beforeRequestSent,responseStarted`, got "request"). **F is a no-op on FF**; the
  FF F cells are a baseline re-run. This is a **measurement limitation**, not a
  result: the F variant cannot block external network on Firefox with the current
  Selenium BiDi client. The conclusion "external network is not the driver"
  rests on the Edge F (which worked) and on the design fact that the fixture is
  fully local except avatar images (which are one-shot loads, not ongoing work).

## E. Conclusion (v1, original text — **superseded by §A and §F above**)

> This was the v1 conclusion as written. The FF-idle=replay finding (item 1b)
> **stands**. Items 1a, 2, 3, and the "supports" bullets are **corrected in §A
> (limitations) and §F (final)**: v1 never removed the table layout (B2/C2 did not
> run; C was `visibility:hidden`, keeping layout), ran the CSS variants after
> navigation, and captured no valid Edge trace — so it could NOT exclude layout or
> engine tasks for the FF-nav and Edge-idle frames. Read §F for the verdict.

v1 reported:

1. **Firefox pays in TWO places.**
   - **At navigation** (pre-FCP): `nav_max` 229–405 ms across all variants. *v1
     claimed this was NOT removable by any content intervention and was "a fixed
     load cost". **This is unsupported** — the only valid pre-nav v1 intervention
     was G2 (replay block), which shows the replay data path is not the sole
     cause; layout (B2/C2) was never tested. See §F.*
   - **At idle** (post-FCP+500 ms): `idle_max` 78–168 ms — **this IS the
     contributors-replay auto-play animation loop** (E2 IO-no-op → 36–47 ms,
     G2 replay-blocked → 33–43 ms; E1 RO-no-op and G1 canvas-hide do NOT remove
     it). **This finding stands** (document-start variants).
2. **Edge pays at idle** (`idle_max` 576–645 ms, `nav_max` 70–99 ms clean). *v1
   called it "a fixed Blink/renderer idle cost of the large DOM". **Over-stated**
   — layout was not removed and no valid trace was captured; §F downgrades this to
   "invariant to tested interventions; layout and engine cause unresolved."*
3. **Two engines freeze differently** — FF partly the replay (idle) + a nav cost;
   Edge a per-idle cost surviving replay block. *"Replay causes the freeze" holds
   for **Firefox idle** only — correct.*
4. v1's "supports Edge idle ≠ any page feature (cost in the renderer)" is
   **narrowed to**: the Edge idle frame is invariant to the *tested* (paint-only /
   replay) interventions; **layout not excluded, engine task not traced**.
5. Combined with the comparison report: the `?all=1` full table carries all three
   frames; the virtualized default is much lighter (still true — DOM reduction).


## Raw results

- Run **49624715361** (commit `f048ed3`, workflow `magpie-isolation.yml`) —
  **all steps success**; artifact **`magpie-isolation-results`** (id 16926903516).
- Artifact contents: `iso-ff/` and `iso-edge/` (per-variant subdirs, 360 run
  JSONs + 360 sampler JSONs), `summary-iso-{ff,edge}-{variant}.csv`, `env.json`,
  `fixtures/fixture-dec12-{manifest,SHA256SUMS}.json`.
- **Integrity**: 360 runs ok / 0 bad; 0 negative CPU deltas; 0 missing samplers;
  all 72 cells × 5 reps; 0 retried cells.
- **Comparison run**: `../pre-virtualization-2026-12-12/comparison-report.md`.
- **Variant design**: `isolation-experiment.md`; harness fixes + audit in
  `harness-changes-audit.md` and `../harness-audit.md`.
- The F (Firefox) caveat is recorded in the run JSONs (`variant_note =
  F:bidi-FAILED:...`) and disclosed in §D; the Edge CDP trace limitation is
  recorded (`trace_failure = no debuggerAddress in capabilities`), not silent.

# Isolation experiment — Magpie contributors historical page (2026-12-16, v2)

Identifies the source of the long frames on the **corrected Dec-12 historical
fixture** (`magpie-contributors/fixture-dec12`, 2688 rows @ `6f4848f0c5`), by
isolating one factor at a time. All runs use the SAME fixture, SAME browser
launch (Firefox 162 + Edge via Selenium, headless, explicit `--binary-path`),
SAME GitHub-hosted Windows 2025 runner, SAME harness. The only variable is the
variant (the intervention).

> **Experimental design caveat**: this is a frozen-fixture diagnostic, not a
> product A/B test. Each intervention is a *diagnostic* manipulation to attribute
> the long-frame cost; it may change page behavior. Results attribute cost, not
> fix the page. See "Causal evidence" in the report.

## What v2 corrects about the v1 run (49624715361)

The v1 run isolated the **Firefox idle** frame (replay auto-play) cleanly, but
three design/measurement defects limited what it could conclude about **layout**
and the **navigation** / **Edge-idle** frames. v2 fixes them:

1. **B2/C2 never ran.** v1 used variants `A,B,C,D,E1,E2,F,G1,G2`; `B2`/`C2`
   (`display:none`) were defined but not in the matrix. So v1's "layout is not
   the cause" claims were **unsupported** — v1 only removed *paint*, not layout.
2. **CSS variants applied AFTER navigation.** v1 injected B/C/D/G1 CSS via JS
   `d.get(page_url); ...; apply_variant(...)` — after first parse + first layout.
   They could not affect the pre-FCP cost at all. v2 injects them
   **server-side into the HTML `<head>`** (before `</head>`, before the body is
   parsed) so the rule is in the document at parse time.
3. **F (network) applied AFTER navigation + broken on FF.** v1's F blocked only
   its own fixture-server Host-header and armed CDP/BiDi *post-load*; avatars are
   direct external fetches the local server never sees, so v1's `external=0` was
   meaningless. On FF the BiDi call also failed (`phases=["request"]` is invalid
   for Selenium 4.55). v2 arms a real browser-side block **before** `d.get()` and
   verifies effect via request counters + in-page evidence.
4. **No valid Edge CDP trace.** v1 recorded `trace_failure=no debuggerAddress`
   (it only checked `goog:chromeOptions`; Edge exposes `ms:edgeOptions`) and the
   integrity check treated it as informational. v2 extracts Edge-aware addresses,
   adds `--remote-debugging-port` + DevToolsActivePort fallback, and the checker
   **fails hard** if a required capture is missing/invalid.
5. **Edge driver version was null.** v2 reads `msedge.msedgedriverVersion`.
6. **No fail-hard on validation / matrix / effectiveness.** v2's checker
   re-derives the expected matrix from `--variants/--scenarios/--reps` and fails
   on any missing cell, failed validation, shared/missing sampler, negative CPU
   delta, bad interval, absent trace/profile, or CSS variant whose computed
   effect did not take.

## Variants (what each actually does, and WHEN)

| ID | Intervention | When | Mechanism (verified) |
|---|---|---|---|
| A | None | — | baseline; identical to the canonical fixture |
| B | `.cw-wrap{visibility:hidden}` | **before parse** (server HTML `<head>` inject) | keeps layout, removes paint of the wall |
| C | `.cw-wrap table.cw tbody{visibility:hidden}` | before parse | keeps tbody layout, removes table paint |
| B2 | `.cw-wrap{display:none}` | before parse | removes `.cw-wrap` from layout (HTML still parsed/DOM built) |
| C2 | `.cw-wrap table.cw tbody{display:none}` | before parse | removes tbody rows from layout (DOM still built) |
| G2 | block `/contributors/replay.json` (fetch reject) | document-start preload | replay init returns → no animation, no canvas |
| C2G2 | C2 (display:none) + G2 (replay block) | before parse + preload | layout-removed table AND no replay (interaction check) |
| F | external network block (browser-side) | **before navigation** | Edge/Chrome: CDP `Network.setBlockedURLs`; Firefox: BiDi `add_request_handler(cb)` where cb calls `Request.fail()` for matching URLs |

> B/C test **paint**; B2/C2 test **layout**. `display:none` does **not** stop
> HTML parsing or DOM construction — those (parse/DOM vs layout vs paint) are
> separated further below if B2/C2 show layout matters.

## Evidence for the variant design (from the fixture source)

The page loads four scripts: `omarchy.js`, `contributors-replay.js`, `docs.js`,
`wall.js`. The **replay** (`contributors-replay.js`) is the only persistent-activity
candidate:

- It builds a `<canvas>` stage + history canvas, runs an ongoing rAF loop
  (`frame`, line 663) started by `wake()` (line 665) and `play()`.
- The **auto-play** path: after settle, `go()` requires `seenOnce && !chosen`;
  `seenOnce` is set by the **IntersectionObserver** (line 854, threshold .35).
- The **ResizeObserver** (line 807) calls `wake()` on resize but does not gate
  auto-play. So an IO no-op stops auto-play; an RO no-op does not (v1 confirmed
  this for the **Firefox idle** frame — that result stands).

## What the fixtures serves (network reality)

The historical fixture is fully local except avatars (`avatars.githubusercontent.com`,
`pbs.twimg.com`) and analytics (posthog, cloudflareinsights) — direct browser
fetches the local fixture server can never see. v2's F blocks them **browser-side,
before navigation**, and records matched/failed request counts (Edge CDP, FF BiDi
handler) so the block is verifiable, not assumed.

## Scenarios

`open` (nav + post-FCP), `idle10s` (page at rest — replay auto-play shows up
here), `scroll_down`, `resize`. 5 reps per cell, interleaved (rep-outer).

## Analysis

`analyze_isolation.py --root <out> --variants A,B,C,B2,C2,G2,C2G2`. Phase-split
medians + p90 + max + std + per-rep raw, and a dedicated **layout-isolation view**
(A vs B vs B2, A vs C vs C2) for the paint-vs-layout question.
`check_isolation_integrity.py` **fails hard** on the matrix, validation, samplers,
negative CPU, capture trace/profile, and CSS effectiveness.

## Integrity checks (run in CI, fail-hard)

1. Every `(browser, variant, scenario)` has exactly `reps` runs (no missing cell).
2. Unique run keys; run's browser/variant/scenario match its artifact path.
3. `validation.ok` for every run.
4. Every run references an existing, parseable, non-empty sampler; no sampler is
   shared by >1 run.
5. No negative CPU deltas; plausible sampling intervals.
6. Capture cells (A/open, G2/open, B2/open, C2/open per browser) have a real
   trace (Edge: file + events>0 + tracingComplete) / profile (FF: file + parseable).
7. CSS variants' computed effective state took (visibility/display as intended +
   injected style marker present); a run that didn't is invalid.

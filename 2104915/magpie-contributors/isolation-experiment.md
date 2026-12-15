# Isolation experiment — Magpie contributors historical page (2026-12-16)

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

## Variants (what each actually does)

| ID | Intervention | Mechanism (verified against fixture source) | Keeps / removes |
|---|---|---|---|
| A | None | baseline | — |
| B | `.cw-wrap { visibility: hidden }` | contributors main body stays in layout (space reserved), not painted | keeps layout cost; removes paint of the wall |
| B2 | `.cw-wrap { display: none }` | contributors main body removed from layout too | removes layout + paint |
| C | `.cw-wrap table.cw tbody { visibility: hidden }` | only the large table body hidden (rows stay in layout) | isolates the table from the rest of `.cw-wrap` |
| C2 | `.cw-wrap table.cw tbody { display: none }` | table body removed from layout | isolates layout vs paint for the table |
| D | disable `filter`/`backdrop-filter` on the **confirmed** elements | `[data-theme="dark"] .bird`, `.btn .bird-inv` (`filter: invert(1)`), `nav` and `.toc-bar` (`backdrop-filter: saturate(1.4) blur(14px)`) — verified in `docs.css` | removes ONLY the filters that exist; nothing else touched |
| E1 | `ResizeObserver` no-op (document-start preload) | replaces `window.ResizeObserver` with a stub whose `observe` is a no-op; the replay's `new ResizeObserver(...).observe(stage)` (replay.js:807) never fires → `wake()` not called on resize | removes RO-triggered relayout/redraw; **the replay's auto-play is NOT gated by RO** (it is gated by the IO + settle timer) |
| E2 | `IntersectionObserver` no-op (document-start preload) | replaces `window.IntersectionObserver` with a stub; the replay's `io.observe(stage)` (replay.js:854) never sets `seenOnce` → `go()` never calls `play(true)` → **the replay's auto-play rAF loop never starts** | removes the IO-gated auto-play animation loop |
| F | external network block (browser-side) | CDP `Network.setBlockedURLs` (Edge) / BiDi `network.addIntercept` (FF) for `avatars.githubusercontent.com`, `pbs.twimg.com`, posthog, cloudflareinsights | removes avatar/analytics *requests*; the wall table + replay data are local (no network) |
| G1 | hide Replay canvas visual output | `.rp-stage canvas { visibility: hidden }` (CSS, post-load) | removes the replay's *paint*; the replay's rAF loop still runs (script/CPU kept) |
| G2 | block `/contributors/replay.json` (document-start) | `window.fetch` wrapper rejects only that URL → the replay's init (replay.js:62) fails → no replay data, no animation | removes the replay's data + its auto-play animation; wall.js unaffected (historical fixture's wall.js does NOT fetch) |

## Evidence for the variant design (from the fixture source)

The page loads four scripts: `omarchy.js`, `contributors-replay.js`, `docs.js`,
`wall.js`. The **replay** (`contributors-replay.js`) is the only persistent-activity
candidate:

- It builds a `<canvas>` stage + a `<canvas>` history and draws the bird face by
  face (lines 88, 175–187, 257, 450).
- It runs an **ongoing rAF loop** (`frame`, line 663): `if (playing || (seen && (busy || moving))) raf = requestAnimationFrame(frame)`.
- The loop is started by `wake()` (line 665), which is called by the
  **ResizeObserver** (line 807) and by `play()` (line 668).
- The **auto-play** path: after the page settles, `settle()` polls until calm then
  `go()`; `go()` requires `seenOnce && !chosen` (line 857); `seenOnce` is set by
  the **IntersectionObserver** observing the stage at 35% threshold (line 854–856).
- So: **E1 (RO no-op) does NOT stop auto-play** (auto-play is IO-gated, not RO-gated).
  **E2 (IO no-op) DOES stop auto-play** (no `seenOnce` → no `go()` → no `play(true)`).
- The replay early-returns at line 28 if `#replay`, `fetch`, or `ResizeObserver` is
  absent — which is why E1/E2 must **replace the constructor**, not delete it
  (deleting it would make `new ResizeObserver` throw and could crash the page).

This is why E1 and E2 are separate: they gate **different** parts of the replay's
ongoing work, and only one of them (E2) stops the auto-play animation.

## What the fixtures serves (network reality)

The historical fixture is fully local (`default.html` IS the 2688-row table;
`contributors/replay.json` is served locally). The only **external** requests are
avatar images (`avatars.githubusercontent.com`, `pbs.twimg.com`) and analytics
(posthog, cloudflareinsights) — these are direct browser fetches the local fixture
server can never see, so F blocks them **browser-side**.

## Scenarios

`open` (nav + post-FCP), `idle10s` (page at rest — the replay's auto-play shows up
here as idle-phase frames), `scroll_down`, `resize` (layout/RO). 5 reps per cell.

## Analysis

`analyze_isolation.py --root <out> --variants A,B,C,D,E1,E2,F,G1,G2`. Phase-split
medians + p90 + max + std per (browser, variant, scenario), and A→X deltas.
`check_isolation_integrity.py` verifies unique sampler files, no negative CPU
delta, sample counts, and the Edge trace.

## Integrity checks (run in CI)

1. Every run JSON references a `sampler-<key>.json` that exists (no shared sampler).
2. No cell has `negative_deltas > 0` (the F1 fix).
3. Edge capture cell produced a real `chromium-trace.json` (the F4 fix).
4. Every (browser, variant, scenario) cell has ≥5 valid runs.

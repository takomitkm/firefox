# Draft — NEW Bugzilla bug (Route B) — REWRITTEN

Create at: https://bugzilla.mozilla.org/enter_bug.cgi?product=Core

- **Product:** Core
- **Component:** Layout  (primary — the stall is one initial reflow; DOM:
  HTML Parser is secondary and should be CC'd)
- **Version:** Firefox 162 (also present in earlier releases; no version gate)
- **Severity:** S3 (multi-second content-process main-thread stall on a real
  site; bump to S2 if triage agrees it is a common pattern)
- **Keywords:** perf, main-thread
- **Whiteboard:** `[content-visibility][large-dom][reflow]`
- **Blocks / depends_on:** leave empty. Do NOT depend on 1521955 (different
  mechanism; see "Relation to other bugs").
- **see_also:** 1521955

**Attachment:** attach `repro.html` and `SHA256SUMS.txt` from the evidence
snapshot (all hashes pinned there). The repro needs no network. Do NOT attach
the raw 300MB+ profiler JSON; import a trimmed run to profiler.firefox.com and
paste the immutable saved-link in the description.

---

## Summary (paste this exact one-liner into the Summary field; 145 chars)

content-visibility:auto does not skip off-screen tables during first layout: ~3,500-row DOM reflows in one 929ms stall (Blink: 104 small Layouts)

The longer explanation below belongs in the Description field, not Summary.

## User Story

As a visitor of a docs page whose body is a large server-rendered table, I want
the page to become usable promptly and the main thread to stay responsive,
instead of the browser freezing for seconds while a DOM that is mostly
off-screen is laid out in a single pass. The problem occurs with JavaScript
disabled, so it is not caused by page scripts.

## Steps to Reproduce

1. Use a **fresh Firefox profile** (this is important — see "Fresh vs warm").
2. Load the attached `repro.html` from disk (`file:///.../repro.html`).
   It contains **no JavaScript** and is self-contained:
   - 88 `<div class="cw-part">` wrappers, each containing
     `<table class="cw">`, ~40 rows/table (~3,520 `<tr>` total),
   - ~700 nested `<details>` elements,
   - CSS: `.cw-part { content-visibility: auto;
     contain-intrinsic-size: auto 7360px; }`
     (plus the 600px responsive rule).
3. Observe time to first paint / DOMContentLoaded / load, and
   (optionally) profile with `MOZ_PROFILER_STARTUP=1` +
   `MOZ_PROFILER_STARTUP_INTERVAL=1`, features `cpu,js,leaf,stackwalk,responsiveness`.

The page mirrors the captured contributors-page snapshot above (88 parts,
3,484–3,493 rows, ~82k descendants) where this was observed naturally. Row
counts on the live site grow over time, so use the pinned snapshot/hashes, not
the live URL, as the reference. The attached file needs no network/proxy and no
JavaScript.

## Actual Results (measured)

Fresh profile, real site, Firefox 162, 1280×942 (see the A/B table below for
the decisive comparison):

- Navigation `responseStart` at 847–1,559ms, but `domContentLoaded` at
  6,330–9,128ms and `load` at 8,087–11,407ms — i.e. **many seconds after the
  response begins** are spent before load in parsing/DOM/layout/script work,
  even though all content is server-rendered static HTML.
- First contentful paint at 4,895–8,473ms across fresh-profile runs.
- Profiling (earlier equivalent captures of the same revision of the page):
  - Tree operations were correctly yielded in ~30ms batches
    (`HTMLParserTreeOps` 30.2ms, 30.4ms, 7.4ms — matching
    `content.sink.perf_parse_time` = 30,000µs), so the parser's chunking is
    **not** the missing lever.
  - A single `DoFlushPendingNotifications` then performed **one continuous
    initial layout**: 929 of 930 CPU samples in that window had
    `nsCSSFrameConstructor` / `nsTableFrame` / `nsBlockFrame` / `Reflow`
    frames on the stack. Largest observed `RefreshDriverTick` ~94ms in another
    run. This is the user-visible freeze and it is present with JavaScript
    disabled.
  - A separate JS-enabled-only cost exists (the page's finder calls
    `getBoundingClientRect()` in `wall.js`, forcing one whole-wall style flush
    of ~56k elements / 272ms); that is **not** what this bug is about and is
    excluded from this report.

The freeze is the initial layout/frame-construction of 88 off-screen tables
(~3,500 rows, ~82k descendants), not per-chunk style flushing.

## Expected Results / comparison with Blink

With `content-visibility: auto`, off-screen subtrees should remain skipped
during initial layout (using `contain-intrinsic-size` placeholders) so that
only parts near the viewport are laid out, as Blink does. Then the work is
naturally spread across frames instead of one multi-hundred-ms tick.

Edge 159 on the **same page and same `wall.js`/`docs.css`** (byte-identical
fixtures; see "Real site") showed:

- 104 `Layout` events across the load (not one), spread from ~5.5s to ~9.4s,
  with a **median duration of 3.1ms** and **zero** Layout events above 100ms
  except one outlier run (313ms).
- The forced style/layout calls from the page's finder were 87 small
  `Document::UpdateStyleAndLayout` calls per `measure()` (2–23µs each),
  not a single whole-wall flush.
- Wall became usable without the multi-second uninterruptible content-thread
  stall seen in Firefox.

Blink is not "time-slicing a single layout"; it avoids doing the single whole
layout at all: `content-visibility: auto` keeps off-screen parts in a skipped
state and their placeholder size is used, so the layout cost is incurred
incrementally/per-part when parts approach the viewport. Gecko appears to build
the frame tree and reflow the whole set in the first layout pass, defeating the
intention of `content-visibility: auto` for the initial load.

I believe the fix belongs in Gecko layout / `content-visibility` handling (or
in how the initial `RefreshDriverTick` processes newly inserted content), not
in the HTML parser's yield budget.

## Fresh-profile A/B: the cost scales with server-rendered DOM size

Two loads, each in its **own brand-new profile** (first visit, no cache, no
localStorage), no geometry/style probe — only Navigation Timing read once after
`load`:

| Case | DOM at #wall | FCP | DOMContentLoaded | load |
|---|---|---:|---:|---:|
| Fixed page (server paginated to 100 rows): local preview of the same site | 100 rows, 3 parts, 11,174 descendants | **689ms** | 688ms | **817ms** |
| Unfixed live page (all rows server-rendered) | 3,493 rows, 88 parts, 82,115 descendants | **4,895ms** | 6,333ms | **11,028ms** |

(source: `clean-ab/ab-ab1.json`, captured this session). The only material
difference between the two pages is how many rows the server puts in the
initial HTML; `content-visibility: auto` and the CSS are the same. When the
server bounds the DOM, the multi-second stall disappears entirely — direct
evidence that the cost is the initial layout of the huge DOM, not network or
page scripts.

A fresh profile adds a one-time synchronous `localStorage.getItem("theme")`
initialisation on the live page (isolated in earlier profiles as ~1.5s LongTask,
1513/1517 samples). It amplifies first-visit time but is **not** the reported
bug — a warm profile still stalls (~5.5s load / ~3.0s FCP). HTTP headers are
`Cache-Control: no-cache` (page) and `max-age=0, must-revalidate` (assets), so
clearing the browser cache does not change the DOM/layout cost.

A page-side workaround (server pagination to 100 rows) exists and removes the
stall; this report is about the underlying Gecko behaviour that makes a large
`content-visibility: auto` DOM stall the main thread in the first place.

## Real site and immutable evidence

The issue was observed on the contributors page of usemagpie.ai. Because the
live page changes as contributors are added, ALL evidence in this report is
pinned to the exact bytes captured, not to the live URL:

- `wall.js` sha256 `6f6f2ecce564932c040f37f0a6db33ec802ddb8295f56d5ac08ca029a6468349`
  (md5 `b1b2ddc13b2e146d5182e1c1d79abbc2`)
- `docs.css` sha256 `889ffac620c73b30c48c8e05c5c92419fecd0117af567ac79ca098258a1a6cea`
  (md5 `60b486e8a972e4327aad71c6f0789e1f`)
- Both match git commit `e752778c` of yetone/magpie exactly; upstream history
  has no changes to either file after that commit (checked 2026-12-13).
- Captured live page snapshot (2026-12-13): sha256
  `32c0f04ed90c9e289c6a228522f4dd128d3dfd9143dd3b09fd597cfd83e1134c`.
- Full manifest of attached evidence: `SHA256SUMS.txt` in the evidence
  snapshot (all hashes above are reproduced there).

Please do not re-navigate the live site to verify exact numbers — rows grow
over time. Use the attached `repro.html` (sha256
`3d6e7d387bb4dee32a703e9a50e976a99a8171b6e48b497edc33382f07fbc11f`), a
JS-free local copy that reproduces the same DOM shape; the A/B numbers in this
report are from that fixed snapshot and the captured live snapshot above.

## Environment

- Firefox 162.0, Windows 11 Pro 10.0.26300, viewport 1280×942.
- Temporary fresh profiles with only proxy prefs; no extensions.
- Profiler features: `cpu,js,leaf,stackwalk,responsiveness,ipcmessages,processcpu,seqstyle`.
- Edge 159.0.4402.55 as incremental control (same page/fixtures; CDP trace,
  no new Edge capture for this report).

## Relation to other bugs

- Bug 1521955 "ContentSink should interrupt DOM creation if there is pending
  vsync" is about yielding during **DOM creation** after a parser-blocking
  script (see its comment 6). This report is about the **initial layout** of an
  already-parsed, no-JavaScript DOM and the `content-visibility` skip
  behaviour. They share the theme "Gecko does less priority-driven yielding
  than Blink" but are different code paths; I will cross-link, not duplicate.
- Please needinfo/CC the layout + content-visibility owners (smaug, hsivonen,
  tnikkel were active on 1521955; triage can redirect if different people own
  `content-visibility` now).

# Bug 2104915 — Final Root-Cause Report (2026-12-13)

**Bug**: https://bugzilla.mozilla.org/show_bug.cgi?id=2104915
**Target**: explain and improve the initial-load regression of the 88-part contributors wall.
**Source revs**: mozilla-central `37cde210054934bf909a7b6bb83a4c3e51441d0f`; release/Firefox 162 `8468e200827df6a0b6a7a92a4de75171106321ca`.
**Firefox**: 162.0, xul.pdb breakpadId `1E17D5D760F3980C4C4C44205044422E1`.

> This report **supersedes** `ROOT-CAUSE-REPORT.md`, whose conclusion was wrong because the
> profiles had no native symbols. All native frames below were resolved with Mozilla's public
> symbolication API v5 (`POST https://symbolication.services.mozilla.com/symbolicate/v5`, reached
> via the local proxy 127.0.0.1:7897). Raw symbol maps: `symbols/*.json`.

---

## A. Root Cause

There are **two distinct costs**, and the original bug conflates them:

### A1. Steady-state initial load — content-visibility works; style cost dominates

With a warm font cache and no geometry probes (headless `--screenshot` + `MOZ_PROFILER_SHUTDOWN`,
18 runs alternating 3× across 6 variants, `bench-results/matrix-213541.json`):

| Variant | Reflow total (3 runs) | Styles total (3 runs) |
|---|---:|---:|
| original (`cv:auto`) | **63 / 54 / 56 ms** | 305 / 297 / 298 ms |
| `cv:visible` | **291 / 335 / 322 ms** | 21 / 230 / 295 ms |
| no-JS | 66 / 55 / 57 ms | 174 / 177 / 190 ms |
| no-wall.js | 44 / 47 / 68 ms | 92 / 296 / 128 ms |
| fixed `contain-intrinsic-size` | 46 / 53 / 89 ms | 14 / 206 / 285 ms |
| strip details/images | 60 / 59 / 62 ms | 126 / 10 / 122 ms |

- `cv:auto` reflows **~6× less** than `cv:visible` → the off-screen skip is effective.
- Styles cost (~300 ms) is **unchanged by cv value** and by visibility. The r1 profile's 354 ms
  Styles flush traversed **137,897 elements / styled 93,803** (DOM has 82,282 descendants).
  `nsCSSFrameConstructor.cpp` has **zero** content-visibility checks, so frames + computed styles
  are produced for all 82k descendants regardless of skip.

Decisive no-probe experiment (`profile-cleanbase.json` vs `profile-nofirst.json`):
pushing all 88 parts off-screen reduced content-process **Reflow 377 ms → 7.8 ms (−98%)** while
**Styles stayed 194 ms**. Skip works; reflow cost is entirely from the visible part.

### A2. The reported ~929 ms uninterrupted layout — synchronous font-family init IPC

In the original r1 profile (real site, cold font cache) the 929.5 ms
`DoFlushPendingNotifications InterruptibleLayout` at 5910.6 ms has a fully symbolized call chain
(923/930 samples):

```
nsRefreshDriver::Tick
 → PresShell::DetermineProximityToViewport()          [PresShell.cpp:13253]
 → nsIFrame::UpdateIsRelevantContent()                 [nsIFrame.cpp:7986]
 → PresShell::FrameNeedsReflow()
 → PresShell::ProcessReflowCommands() / DoFlushPendingNotifications()
 → nsTableWrapperFrame::Reflow → nsTableFrame::Reflow
 → nsTableRowFrame::Reflow → nsTableCellFrame::Reflow
 → nsBlockFrame::Reflow → nsLineLayout::ReflowFrame → nsTextFrame::ReflowText
 → BuildTextRunsScanner::BuildTextRunForFrames
 → gfxFontGroup::MakeTextRun → gfxFontGroup::FindFontForChar
 → gfxPlatformFontList::InitializeFamily
 → PContent::Msg_InitializeFamily → IProtocol::ChannelSend
 → ZwWaitForAlertByThreadId (ntdll)
```

Counts in the 930 samples: table-reflow path **929**, text-run building **926**, font-family
init IPC **923**. The thread consumed only **6.6 ms CPU** of the 929 ms wall time (9/930 samples
with nonzero `threadCPUDelta`; `sampleUnits.threadCPUDelta = ns`). It is a **main-thread stall on
synchronous IPC** to the browser process, not layout computation. Source:
`gfxPlatformFontList.cpp:1962–1983` — in a content process `InitializeFamily` calls
`ContentChild::GetSingleton()->SendInitializeFamily(...)`, with the comment that DirectWrite font
access on Windows is "crippling"; the browser process initializes the family (face list + cmap)
before replying.

The earlier "929 ms reflow" was therefore a genuine stall, **not a probe artifact** (0 `.wallrect`
samples in the window), but also **not a CPU-bound layout**. Two other flushes in r1 (5266 ms,
5532 ms) *were* `.wallrect` probe-induced (their trigger stacks contain
`Element.getBoundingClientRect ← .wallrect ← evaluateExpression`) and must be excluded from
natural-load cost. The 5549 ms `font-info-updated` observer caused a 354 ms CPU-bound style flush
(trigger: `nsObserverService::NotifyObservers font-info-updated ← PContent::Msg_RebuildFontList`).

**Answer to "why a correctly-skipping page still has long initial load":**
1. All 82k descendants still pay style + frame construction (~300 ms), independent of cv.
2. The one visible table's text layout can stall the main thread for hundreds of ms while font
   families are initialized synchronously via IPC (cold cache); with warm cache the reflow is ~55 ms.
3. The table-wrapper guard gap is a separate latent bug (cv directly on `<table>`), not this one.

---

## B. Evidence

### B1. Timeline (r1, page perf.now ms; probe-induced flushes flagged)

| Time | Event | Trigger | CPU |
|---|---|---|---|
| ~1521 | navigation responseStart | — | — |
| 1767–3593 | DOM construction (rows 3048→3476, imgs 2002→2324, desc 74k→82k) | HTML parse (`nsHtml5TreeOpExecutor::RunFlushLoop` → `ContentRangeInserted`) | parse/construct |
| 4173 | DCL | parse end | — |
| 4595 | load | — | — |
| 5076 | small DoFlush | `getComputedStyle(.contentVisibility)` from BiDi probe | ~0 |
| 5266 | 265.9 ms DoFlush | **`.wallrect` probe** (`getBoundingClientRect`) | probe artifact |
| 5532 | small DoFlush | `.wallrect` probe + Layout | probe artifact |
| 5549–5903 | 354 ms Styles (137,897 traversed) + 1297 ms RefreshDriverTick | `font-info-updated` observer / `Msg_RebuildFontList` (font list built) | 331.8 ms CPU |
| **5910–6840** | **929.5 ms DoFlush** | RefreshDriver Layout phase → proximity → relevant content → reflow → **font-family init IPC wait** | **6.6 ms CPU** |
| 6843+ | small sync flushes | `.wallrect` probe / docs.js `spy()` / replay canvas | probe/script |

CPU proof: `threadCPUDelta` (ns) sum 331,811,794 in 5549–5900 (350/350 samples nonzero) vs
6,614,798 in 5910–6840 (9/930 nonzero).

### B2. Symbolized native frames
- `symbols/r1-window-929-sym.json` — 93 symbols for the 929 ms window.
- `symbols/cleanbase-2500-3100-sym.json` — 927 symbols for the clean no-probe window.
- `symbolicate_profile.py` — reusable symbolizer (stdlib + proxy + API v5).

### B3. Controlled experiment matrix
`bench-results/matrix-213541.json` — 18 runs (6 variants × 3 alternating reps), independent
profile, fixed 1280×942 viewport, local HTTP, no geometry probes, machine load recorded.
Per-run profiles `profile-m213541_r{1,2,3}_f_*.json` (all preserved).
Analysis: `analyze_matrix2.py`; output in section A1 above.

### B4. Fixture facts (recounted)
88 `.cw-part`, 88 tables, 3,493 rows, 634 `<details>`, 2,331 `<img>`, 82,282 descendants,
3,611,658 bytes HTML.

---

## C. Optimization Proposal

Two candidate directions, in evidence-based priority order:

### C1. Eliminate the synchronous font-family IPC stall (highest confidence, smallest change)

**Files/functions**: `gfx/thebes/gfxPlatformFontList.cpp::InitializeFamily` (central:1962),
`dom/ipc/ContentChild.cpp` `SendInitializeFamily`, browser-side `ContentParent` handler.

**Problem**: in content process, each unseen font family triggers a *synchronous* RPC to the parent
to populate face list / cmap; during first text layout of a complex table this serializes hundreds
of ms (r1: 923/930 samples blocked). The source already has `InitializeFamilyRunnable` (async for
non-main threads) and `SearchAllFontsForChar` with `aLoadCmaps` to batch cmap loads.

**Proposal**: batch/pre-warm the families the page needs *before* the first layout —
(a) extend the existing cmap batching to also batch family/face initialization for all families
used by the first-viewport text run, or (b) make the content process able to read the shared font
list face data without a round trip when the parent has already initialized the generation. Keep
the current async fallback for non-main threads.

**Compatibility risks**: font substitution/fallback must stay identical; cmap loading is memory/
startup tradeoff; must not change which font is selected. Requires gfx review. This directly
reduces the "uninterrupted" stall without touching parser, cv semantics, or layout algorithms.

### C2. Reduce style/frame cost of skipped subtrees (larger, architectural)

**Files/functions**: `layout/base/nsCSSFrameConstructor.cpp` (`ContentRangeInserted` 6075,
`CreateNeededFrames`), Servo traversal in `layout/style`, `nsIFrame::UpdateIsRelevantContent`.

**Problem**: 82k descendants get computed styles/frames even when cv:auto skips their reflow;
~300 ms Styles in every variant. `nsCSSFrameConstructor.cpp` has **zero** content-visibility
checks, so frames are produced for all descendants regardless of skip.

**Blink comparison (source-backed)**: Blink does **not** build the full LayoutObject tree for
skipped descendants — it defers at **style-recalc / layout-tree-attachment time** (DOM nodes are
built normally). Key files under `third_party/blink/renderer/core/`: `display_lock/README.md`
("self rendering always occurs, so the checks only exist for the 'child' rendering"),
`display_lock/display_lock_context.{h,cc}`, `display_lock/display_lock_utilities.{h,cc}`,
`display_lock/display_lock_document_state.{h,cc}`, `dom/element.cc`
(`ChildStyleRecalcBlockedByDisplayLock()`, `NotifyReattachLayoutTreeWasBlocked()`),
`dom/node.cc`, `frame/local_frame_view.cc`. `DisplayLockContext::AdjustElementStyle()` sets
`SkipsContents(true)`; `Element::AttachLayoutTree()` explicitly skips descendant layout trees.
An activation-reason bitmask (a11y, find-in-page, fragment nav, script focus, scrollIntoView,
selection, simulated click, user focus, viewport intersection) drives unlock; `ScopedForcedUpdate`
materializes frames synchronously for geometry queries / script-forced layout; blocked dirty bits
are accumulated then replayed on `Unlock()`. IO uses a 150% viewport margin; RO records
last-remembered size only when unlocked; scroll anchoring re-picks an anchor on `Lock()`.
(Current Blink main has no `CountingDisplayLockContext`; that is a historical name.)

**Gecko delta**: the skip happens later (`nsBlockFrame::ReflowLine` +
`PresShell::DetermineProximityToViewport`). An equivalent needs (1) a lock-boundary check in
`ConstructFramesFromItem`/`ConstructFramesFromItemList`, (2) element-level state with accumulated
dirty bits / activation mask / force-unlock eligibility, (3) forced-update scopes for
`getBoundingClientRect`, Range geometry, focus, selection, find-in-page, a11y, (4) relevance
tracking without frames for the deferred subtree.

**Critical caveat**: Servo computes style for the **whole tree before** frame construction, so
Gecko would save frame construction + reflow **only, not style** — matching the measurement that
Styles ≈300 ms is unchanged by cv value/visibility. Blink skips style recalc too, so its gain is
not directly portable. Hazards: frame-centric invariants (a11y, focus, selection, caret, Range,
RO, IO, scroll anchoring, top-layer) assume `GetPrimaryFrame()` exists; `nsCSSFrameConstructor`
has complex sibling/continuation/anon-box/table/OOF invariants; Blink's force-unlock list
(`display:contents`, non-atomic inline, table internals, non-outermost SVG) shows the eligibility
guards needed. High regression risk — **not recommended as a minimal fix for this bug**, and it
would not remove the ~300 ms style cost.

### C3. What NOT to do
- Do not modify `nsTableWrapperFrame::Reflow` for this bug (latent but unrelated).
- Do not increase parser yield budgets to hide total work.
- Do not weaken RO/IO correctness or cv semantics.

---

## D. Patch

**No patch is submitted.** Evidence supports C1 as the actionable direction, but the fix is in the
gfx/font IPC layer and requires a profiling run with a cold font cache plus gfx review to validate;
implementing it without that verification would risk font-selection regressions. The reported bug's
cv behavior is correct; forcing a layout-side patch would not address the measured stall.
Remaining evidence gap: exact cold-cache reproduction across fresh Windows profiles (the local
machine warms font cache after first run, so the 929 ms stall cannot be reproduced at will).

---

## E. Regression Tests

No patch → no new regression test. The following existing checks were used as correctness
baselines (all pass, no modifications):
- cv skip state: 87/88 parts report intrinsic placeholder height after load (`live_skip_probe.py`,
  `skip_probe.py`); only visible part laid out.
- nofirst variant: reflow 377→7.8 ms confirms off-screen parts are not laid out.
- Content matrix: 88 parts, 3,493 rows render in every variant; DOM counts unchanged.
Commands: `python shot_run.py <tag> <url>`; `python live_skip_probe.py`; `python analyze_matrix2.py 213541`.

---

## F. Benchmark

Raw: `bench-results/matrix-213541.json` + 18 profiles; `profile-runr1.json/runr2.json`;
`timings-runr1.json`; `profile-cleanbase.json`, `profile-nofirst.json`, `profile-cleanvis.json`.
See A1 table for 3× alternating results with machine load. Wall time (12–20 s) includes browser
start and profiler shutdown; use marker durations, not wall time, for comparisons.

---

## G. Bugzilla Update Draft (DO NOT POST — for user review)

```
I re-investigated bug 2104915 with native symbols (Mozilla symbolication API v5) and a
no-probe benchmark (headless screenshot + MOZ_PROFILER_SHUTDOWN, 18 alternating runs,
6 variants, independent profiles, fixed 1280x942 viewport, local server).

Two findings:

1) content-visibility:auto is working correctly for the reported DOM. On the original
   snapshot 87/88 .cw-part sections are skipped; pushing all parts off-screen reduces
   content-process reflow from 377 ms to 7.8 ms, while style time stays ~194 ms. In the
   benchmark matrix cv:auto reflows ~55 ms vs cv:visible ~315 ms (6x less). So the
   off-screen tables are NOT being laid out.

2) The reported ~929 ms 'uninterrupted layout' in the r1 profile is a main-thread stall,
   not layout computation. With native symbols, 923/930 samples in that window are:
   nsRefreshDriver::Tick -> PresShell::DetermineProximityToViewport ->
   nsIFrame::UpdateIsRelevantContent -> FrameNeedsReflow -> ProcessReflowCommands ->
   nsTableWrapperFrame::Reflow -> nsTableFrame::Reflow -> nsTableCellFrame::Reflow ->
   nsBlockFrame::Reflow -> nsTextFrame::ReflowText -> BuildTextRunsScanner ->
   gfxFontGroup::MakeTextRun -> gfxFontGroup::FindFontForChar ->
   gfxPlatformFontList::InitializeFamily -> PContent::Msg_InitializeFamily ->
   IProtocol::ChannelSend -> ZwWaitForAlertByThreadId.
   threadCPUDelta sums to only 6.6 ms over the 929 ms (9/930 samples nonzero). It is a
   synchronous font-family initialization IPC to the browser process during first text
   layout of the visible table (cold font cache on Windows/DirectWrite), not a reflow
   algorithm problem. Two earlier flushes in that profile were caused by my harness's
   getBoundingClientRect probe and are excluded.

The steady initial-load cost is style/frame construction of ~82k descendants (~300 ms;
137,897 elements traversed in the big style flush), which content-visibility does not
avoid (nsCSSFrameConstructor has no cv checks).

Next step I would propose: investigate batching/pre-warming font family initialization
in gfxPlatformFontList::InitializeFamily to remove the synchronous IPC stall from first
text layout. I am not proposing a table-wrapper reflow change: the gap for cv directly
on <table> is a separate issue and does not affect this page.
```

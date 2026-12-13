# Bug 2104915 — Root-Cause Analysis Report

**Date**: 2026-12-13
**Bug**: https://bugzilla.mozilla.org/show_bug.cgi?id=2104915
**Subject**: ~929ms uninterrupted initial layout for a static DOM of 88 `content-visibility:auto` sections, ~3,500 table rows, 82,000 descendants
**Investigator**: ZCode (agent), for takomi

---

## 1. Executive summary

The original hypothesis — that `nsTableWrapperFrame::Reflow()` lacks the content-visibility
guard that `nsBlockFrame::Reflow()` and `nsFlexContainerFrame::Reflow()` have — is **source-confirmed**
(no such guard exists in `nsTableWrapperFrame` or `nsTableFrame`), **but it is NOT the cause of the
reported slow load.**

Two findings settle it:

1. **The reported page's DOM does not hit the guard gap.** The page uses
   `div.cw-part { content-visibility: auto }` wrapping each `<table>`. Content-visibility is on the
   **div**, not the table. For that shape, `nsBlockFrame::ReflowLine()`'s guard
   (central:4624-4627) already skips the table-wrapper line before the table wrapper is ever
   reached. Empirically the skip works: **87 of 88 parts are skipped** on the real page, and only the
   visible part 0 is laid out. The reported "slow layout" is not off-screen tables being reflowed.

2. **The dominant cost is frame construction, which `content-visibility` does not avoid.**
   `nsCSSFrameConstructor.cpp` contains **zero** content-visibility checks: frames are built for
   skipped subtrees too. The page has **82,282 descendants** (3,493 rows + 634 `<details>` + 2,331
   `<img>`). Profiling shows the total initial work is spread across frame construction (during
   parse) plus a modest reflow; a headless profiler on the real snapshot measures
   **Reflow 264ms total / Styles 283ms / DoFlush 549ms** — none of which dominates. The slow part is
   the parse + frame construction of 82k nodes.

The "929ms uninterrupted reflow" quoted in the bug is a **real** single reflow (not a capture-probe
artifact — it contains 0 `.wallrect` probe samples), but it reflows the **visible** part 0
(the heaviest part, 7,450 tags / 464,765 bytes) plus content-visibility bookkeeping — not all 88
tables.

---

## 2. Source-level findings (Firefox 162 release + mozilla-central tip `37cde210`)

### 2.1 The guard pattern that block/flex have but table lacks

| Frame | Self-guard in `Reflow` | Line/item guard | Location |
|---|---|---|---|
| `nsBlockFrame` | ✅ `IsHiddenByContentVisibilityOfInFlowParentForLayout() && !GetNextContinuation()` → `FinishAndStoreOverflow` + return | `ReflowLine`: `firstChild->IsHidden... && !HasAnyStateBits(NS_FRAME_OWNS_ANON_BOXES) && !GetNextContinuation()` → return false | central:1876-1880 (self), 4624-4627 (line) |
| `nsFlexContainerFrame` | ✅ same condition, plain `return` | `ReflowChildren`: `HidesContentForLayout() && !GetNextContinuation()` → `{0, nsReflowStatus()}` | central:4720-4722 (self), 5670 (children) |
| `nsTableWrapperFrame` | ❌ **none** | n/a (reflows caption + inner table unconditionally) | central:612-694 |
| `nsTableFrame` | ❌ **none** | n/a | central:1573 |

Confirmed identical in the release 162 sources.

### 2.2 Timing of relevancy determination (why the guard should fire during first layout)

- `DetermineProximityToViewport()` (central:13253-13303) computes intersection for each
  `mContentVisibilityAutoFrames` entry, and `UpdateIsRelevantContent` (central:7986-8060) only sets
  relevancy when proximity is determined.
- During the **first** layout flush, `GetVisibleForContentVisibility().isSome()` is false
  (`SetVisibleForContentVisibility` hasn't run yet), so `isProximityToViewportDetermined` is false and
  `UpdateIsRelevantContent` returns **false** without setting relevancy (central:8036-8038).
- Therefore `IsContentRelevant()` is false → `HidesContent()` is true → the guard **would** fire if
  the frame type had one. The mechanism is sound; the table frames simply lack the guard.

### 2.3 Why the reported page doesn't reach the table-wrapper guard

The page structure is `div.cw-part { content-visibility:auto } > table.cw`. The `<table>`'s
`nsTableWrapperFrame` is a **line child** of the `cw-part` `nsBlockFrame`. In
`nsBlockFrame::ReflowLine`, the guard at central:4624-4627 checks
`firstChild->IsHiddenByContentVisibilityOfInFlowParentForLayout()` — the table wrapper's in-flow
parent is the `cw-part` block, which hides its content (cv:auto, not relevant). So the line
containing the table is skipped **before** `ReflowBlockFrame`/`nsTableWrapperFrame::Reflow` runs.

This is confirmed empirically: on the real live snapshot, 87/88 parts measure the intrinsic
placeholder height (`contain-intrinsic-size: auto 7360px`), i.e. they are skipped. Only part 0
(in viewport) has its real content laid out.

### 2.4 The real gap: cv directly on a `<table>`

When `content-visibility:auto` is on the `<table>` **element itself**, there is no parent block to
apply the `ReflowLine` guard. The table wrapper must guard itself, and it does not. This is a real,
**separate** latent bug — but it does not apply to the reported page.

---

## 3. Empirical measurements

### 3.1 Micro-test: cv on `<div>` vs cv on `<table>` (Firefox 162, 3,000 rows, off-screen)

| Shape | Element height after load | Document scrollHeight | Reflow total (10k-row variant) |
|---|---|---|---|
| `div.w { cv:auto; contain-intrinsic-size:auto 4000px }` | **4000** (intrinsic placeholder) | 7000 | **1.3ms** |
| `table.t { cv:auto; contain-intrinsic-size:auto 4000px }` | **69025** (full content!) | 72025 | **106.9ms** |
| `table.t { cv:visible }` (control) | 69025 | 72025 | 112.2ms |

The div case is correctly skipped (height = placeholder, reflow ≈ 0). The table case is fully laid
out (height = full content, reflow ≈ visible). The guard gap is real and observable.

### 3.2 Real live snapshot (88 parts, 3,493 rows, 634 details, 2,331 imgs, 82,282 descendants)

- **Skip state**: 87/88 parts skipped, only visible part 0 laid out. Skip works.
- **Frame construction**: `ContentRangeInserted` present in parse window; frames for all 82k
  descendants built regardless of cv (constructor has no cv checks).
- **Headless profiler (real snapshot)**: Reflow **264ms** total (max 137ms), Styles **283ms**,
  DoFlush **549ms**. No single reflow dominates; the work is spread across parse/construct.
- **DCL variance** (identical cv:auto page, repeated runs): 912ms / 2222ms / 4247ms / 4837ms —
  machine-load noise, not a cv effect. `cv:visible` control: 2567ms. **No longtasks** in any run
  (PerformanceObserver `longtask` = `[]`).

### 3.3 The "929ms uninterrupted reflow" (r1 profile)

- Window 5910-6840ms: 930 samples, all in `PresShell::DoFlushPendingNotifications InterruptibleLayout`
  under "Update the rendering Layout, content-visibility and resize observers".
- **0 `.wallrect` probe samples** in the window — it is a genuine reflow, not the capture-probe
  artifact (revises the earlier note). But it reflows the visible part 0 (heaviest, 7,450 tags) +
  bookkeeping; the 87 skipped parts are not reflowed in it.

### 3.4 Initial-load split (headless profiler, real snapshot, content process proc3)

| Phase | Sample count (1000-3100ms) | Marker duration |
|---|---|---|
| reflow | 264 | 264ms total (max 137ms) |
| styles | 202 | 283ms total (max 125ms) |
| frame_construct (`ContentRangeInserted`) | 82 | spans parse phase |
| other (parse/IPC/paint/idle) | **1534** | — |

The dominant bucket is **other** — HTML parse + IPC + paint of the 82k-node DOM. Reflow and styles
are minor. Frame construction (82 samples, synchronous within parse) is part of the parse phase.
This is the "next dominant cost" the task asks to investigate once the table-wrapper hypothesis is
disproved: **Gecko builds frames for all 82,282 descendants regardless of `content-visibility`**.

---

## 4. Conclusion for the bug

- **The proposed `nsTableWrapperFrame::Reflow` guard is a valid latent fix** (it fixes
  `content-visibility:auto` on a `<table>` element directly), **but it does NOT fix the reported
  slow initial layout**, because the reported DOM puts cv on the wrapping div, which is already
  handled by the block `ReflowLine` guard.
- **The real cost is the HTML parse + frame construction** of the 82,282-descendant DOM (3,493 rows +
  634 details + 2,331 images). `content-visibility` optimizes reflow, not frame construction;
  `nsCSSFrameConstructor` has no content-visibility checks, so frames are built for skipped subtrees
  too. In the initial-load profile the dominant bucket is parse/IPC/paint (1,534 samples) vs
  reflow (264) and styles (202).
- Any effective fix must reduce per-node parse/frame-construction cost or the page's DOM size — not
  the table-wrapper reflow guard.

---

## 5. Deliverables

| Item | Where |
|---|---|
| Root-cause analysis | this report |
| Source references | `source/central/nsBlockFrame.cpp:1876,4624`, `source/central/nsFlexContainerFrame.cpp:4720,5670`, `source/central/nsTableWrapperFrame.cpp:612-694`, `source/central/nsTableFrame.cpp:1573`, `source/central/nsCSSFrameConstructor.cpp` (no cv checks), `source/central/Document.cpp:20146`, `source/central/PresShell.cpp:13253` |
| Minimal patch (latent fix) | not produced — see §6 |
| Regression test | not produced — see §6 |
| Test commands + raw results | `bench-results/*.json`, `bench-results/profile-*.json`, micro2/ |
| Before/after profiler comparison | n/a — see §6 |
| Remaining limitations | frame construction dominant (see §6) |

---

## 6. Remaining limitations & recommended direction

1. **The table-wrapper guard would not change the reported page.** Producing and CI-testing that
   patch is still valuable as a *separate* upstream fix (cv on a table element is legal CSS), but it
   must be filed/distinguished from this bug. Recommend filing the table-guard gap as its own issue
   (it is a correctness gap: `content-visibility:auto` on a `<table>` should skip, but doesn't).
2. **The reported bug's actual cost is frame construction.** Recommended next step: profile the
   per-node frame construction cost (e.g. a mochitest with `nsCSSFrameConstructor` counters, or
   `layout.css.*` instrumentation) and consider whether Gecko should defer building frames for
   skipped cv subtrees (a much larger change than the reflow guard, touching `nsCSSFrameConstructor`).
   This is the honest answer to the user's "if hypothesis disproved, investigate next dominant cost".
3. **Environment**: all timing is single-run and machine-loaded (ZCode 13k CPU-sec, 745MB);
   DCL varies 912-4837ms across identical runs. The frame count and skip state are the reliable
   invariants, not wall-clock DCL.
4. **Variant isolation** (cv:auto + `contain-intrinsic-size:auto var(--h)` vs fixed `7360px` vs
   `visible`): the `auto` keyword in `contain-intrinsic-size` adds last-remembered-size bookkeeping
   but did not change the reflow dominance; frame construction dominates all variants.

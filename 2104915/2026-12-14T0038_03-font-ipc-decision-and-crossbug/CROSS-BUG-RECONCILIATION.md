# Final Cross-Bug Reconciliation — Bug 2104915 / 2052450 / 1676966

**Date**: 2026-12-14
**Sources**: Bugzilla REST (bugs + all comments, saved in `bugzilla/`), symbolized live-page cold
GHA profile (`gha-results/49125630223/`), pinned source revision `37cde210054934bf909a7b6bb83a4c3e51441d0f`.

## 1. Verified call path (not inferred from function names)

Full native call chains were extracted and symbolized for **all 292 profiler samples** in the
GHA live cold run (`live-init-chains.json`, `trace_init_chains.py`). **100% of them
(292/292) have this chain**, and **none** contain `CommonFontFallback`, `GlobalFontFallback`,
`FindSharedFamily`, or `SearchAllFontsForChar`:

```
ntdll ZwWait... ← IProtocol::ChannelSend ← gfxPlatformFontList::InitializeFamily(Family*,bool)
 ← PContent::Msg_InitializeFamily
 ← gfxFontGroup::AddFamilyToFontList(fontlist::Family*, StyleGenericFontFamily)   [gfxTextRun.cpp:2117-2138]
 ← gfxFontGroup::InitScriptRun<unsigned char>                                    [gfxTextRun.cpp:2928+]
 ← gfxFontGroup::MakeTextRun / BuildTextRunsScanner::BuildTextRunForFrames
 ← nsTextFrame::EnsureTextRun ← nsTextFrame::AddInlinePrefISizeForFlow
 ← nsBlockFrame::PrefISize ← nsLayoutUtils::IntrinsicForAxis
 ← nsFlexContainerFrame::ComputeIntrinsicISize ← ReflowInput ← DoFlexLayout ← Reflow
 ← nsBlockFrame::Reflow (x3) ← nsCanvasFrame::Reflow ← ScrollContainerFrame → ViewportFrame
 ← PresShell::ProcessReflowCommands ← DoFlushPendingNotifications ← RefreshDriver::Tick
```

This is the **explicit font-family initialization path**: `gfxFontGroup::BuildFontList()`
(`gfxTextRun.cpp:2049-2061`) iterates the CSS font-family stack and calls
`AddFamilyToFontList()` for each; at `gfxTextRun.cpp:2121-2122`,
`if (!aFamily->IsInitialized() && !pfl->InitializeFamily(aFamily)) return;`
issues the synchronous IPC. It happens while computing **flex intrinsic sizes during reflow**,
before any glyph/missing-glyph fallback decision.

**Family names / indices**: profiler samples and the `PContent::Msg_InitializeFamily` markers do
not carry family index/name arguments (marker payload is only `{"type":"StackMarker"}`), so exact
family indices are **unknown/uninstrumented**. The live page's CSS stacks are:
`-apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", "Segoe UI", "Hiragino Sans",
"Hiragino Kaku Gothic ProN", "Yu Gothic UI", "Yu Gothic", Meiryo, "Noto Sans CJK JP",
system-ui, sans-serif` and `ui-monospace, "SF Mono", "JetBrains Mono", Menlo, Consolas,
monospace`. The exact repro.html has **no `font-family` declaration** (browser default only).
This matches the observed 6 vs 1 IPC transactions (below) but is a candidate set, not a measured
per-family attribution.

## 2. Why async fallback does not cover this path

- `gfx.font_rendering.fallback.async` (default true) is checked **only** in
  `gfxPlatformFontList::GlobalFontFallback()` (`gfxPlatformFontList.cpp:1486-1492`): for a
  non-fully-initialized family it calls `StartCmapLoadingFromFamily(i)` and skips the family,
  using a later reflow.
- `CommonFontFallback()` (`gfxPlatformFontList.cpp:1386-1400`) has the exact TODO from Bug
  2052450: `// XXX(jfkthame) Should we fire the async cmap-loader here, or let it always do a
  potential sync initialization of the family?` — followed by an unconditional
  `family->SearchAllFontsForChar(...)` (which can sync-init). This gap is **already tracked by Bug
  2052450**.
- Our path is **neither** of the above: `BuildFontList() → AddFamilyToFontList()` initializes
  explicitly named CSS families at font-group construction. There is no glyph lookup, no
  `FindSharedFamily`, no fallback decision, and therefore no place where the async pref is
  consulted. Async fallback is semantically about *delaying fallback rendering*; this path needs
  the family's face list to **build the font group at all**, so deferring would change which font
  renders first.

## 3. Reconciliation with existing bugs

- **Bug 2052450** (NEW, Core/Layout: Text and Fonts, "Font-fallback sync IPC from reflow during
  setup (run 0?) on Svelte-complex-dom"): its comment #0/#3 identify `❯` U+276F missing from
  Segoe UI → `CommonFontFallback` → `SearchAllFontsForChar` → sync `SendInitializeFamily`, plus the
  `XXX(jfkthame)` TODO at `gfxPlatformFontList.cpp:1391` and an unrelated simple-family cmap gate
  issue at `SharedFontList.cpp:578`. Proposed fixes there: idle prewarm of common fallback
  families, batch IPC, parent-side prewarm. **Different call path from ours** (fallback vs
  explicit family init), but **same implementation gap class**: synchronous `InitializeFamily`
  IPC from reflow for cold/uninitialized families.
- **Bug 1676966** (FIXED, 2020-12): "Don't block layout on global font fallback; load character
  maps asynchronously, and then reflow when available" (landed `4a6818e6c81a`, backed out twice,
  re-landed `345d6be71db1`). Introduced `gfx.font_rendering.fallback.async` + `LoadCmapsRunnable`
  for **GlobalFontFallback**. Comment #39 (jfkthame) explicitly says `RecvInitializeFamily` will
  **still be called** "for individual font families that are explicitly referenced from CSS or
  browser prefs, because these will be initialized (synchronously) when first used" — i.e. **our
  path is a known, intentionally-uncovered case**, not a regression.
- **Candidate disposition**: **C — a distinct explicit-family initialization problem**, sharing
  the same `InitializeFamily` IPC mechanism and the same generic fix vocabulary (prewarm/batch)
  as 2052450, but not the same call path. Because 2052450 already tracks the `CommonFontFallback`
  TODO and proposes family pre-init/batching, and because 1676966 explicitly left explicit
  family init synchronous, the right action is **not** to file a duplicate bug: extend the
  discussion on **2052450** with this second call path (and note 1676966 comment #39), rather
  than opening a new issue.

## 4. Corrected quantitative terminology

Audit of all prior docs: one misuse was found and corrected in
`FONT-IPC-PHASE1-6-DECISION.md` ("292 IPC calls" → "292 profiler samples with InitializeFamily
on the stack"). Precise distinction:

| Metric | Value (live cold run1 / warm r2-r3 / repro cold) | Kind |
|---|---|---|
| `InitializeFamily` sample hits | 292 / 5,4 / 2 | **sampled** — profiler stack samples, NOT calls |
| `FindFontForChar` sample hits | 367 / 4,4 / 0 | sampled |
| `nsTableWrapperFrame::Reflow` sample hits | 383 / 22,23 / 116 | sampled |
| `PContent::Msg_InitializeFamily` IPC marker pairs | **6 / 6,5 / 1** | **directly counted** by profiler markers |
| Sum of IPC marker wall durations | **294.0ms / 4.6,4.3ms / 2.0ms** | directly measured marker intervals |
| Largest single IPC wall | **197.4ms / 1.4,1.6ms / 2.0ms** | directly measured |
| CPU time in 929ms r1 window | 6.6ms (9/930 samples nonzero `threadCPUDelta`) | sampled CPU delta (ns) |
| Style flush elements traversed | 137,897 (r1) / ~100k (GHA) | directly counted in `Styles` marker |
| Exact family indices/names per IPC | **unknown** (not in markers; uninstrumented) | — |

**Critical correction to earlier framing**: the stall is NOT caused by "292 round trips". There
are only **6 IPC transactions** on the live page (1 on repro). Cold cost is dominated by **the
parent's per-transaction processing time** (~49ms average, one spike 197ms) versus <1ms warm.
Any fix that only reduces the number of round trips has limited upside here; the parent-side
face enumeration + cmap read is the bottleneck (consistent with the DirectWrite comment at
`gfxPlatformFontList.cpp:1991-1994`).

## 5. Reconciling Bug 2104915's public description

Original claim (comment #0): "content-visibility:auto does not skip off-screen subtrees during
the first layout ... 88 tables / 3,484 rows (~82k descendants) laid out in one uninterrupted
DoFlushPendingNotifications (~929ms)". Corrections:

1. **Standalone testcase**: with the exact `repro.html`, cv:auto **does** skip off-screen DIVs.
   Earlier no-probe experiments: 87/88 parts report the intrinsic placeholder after load; pushing
   all parts off-screen reduced reflow 377ms→7.8ms (−98%) while style time was unchanged.
   The claim "content-visibility does not skip off-screen subtrees" is not supported for the
   DIV-wrapped tables in the attached testcase.
2. **929ms**: in the r1 live-site profile it is a synchronous font-family initialization IPC
   stall inside visible-table text layout (923/930 samples in InitializeFamily→IPC→wait, CPU
   only 6.6ms/929ms), triggered after a `font-info-updated`/`Msg_RebuildFontList` event at DCL
   — not 929ms of uninterrupted reflow computation. Two earlier flushes in that profile were
   harness `.wallrect` probe artifacts and should be excluded.
3. **Cold GHA reproduction**: live page cold IPC wall 294ms / 6 transactions, warm 4-5ms;
   exact repro 1 transaction / 2ms. The font IPC does not reproduce in the original standalone
   testcase.
4. **Costs that remain independently measurable**: style computation for ~82k descendants
   (~300ms; 137,897 elements traversed; `nsCSSFrameConstructor` has no content-visibility
   check), and frame construction of all descendants regardless of cv. These are real, steady
   costs but are not the 929ms stall and not a cv correctness failure for DIV-wrapped tables.
5. **Table-wrapper guard**: the `content-visibility:auto` directly on `<table>` gap exists but
   is expected/spec-approved (user's 12-13 comment #1 references CSSWG #7658); it must not be
   mixed into this bug's fix.

Recommended disposition for **2104915**: keep open but correct the description/whiteboard with a
factual clarification (below); reclassify the root cause from "cv does not skip" to "two separate
costs: steady style/frame work + live-page cold font IPC"; point the font-IPC aspect to
**Bug 2052450** (do not open a duplicate); do not silently close or change status.

## 6. English evidence update for Bug 2052450 (draft — DO NOT POST)

```
Cross-referencing from bug 2104915 (do not post — for reviewer consideration):

I found a second call path that hits the same synchronous gfxPlatformFontList::InitializeFamily
IPC gap analyzed here, and it may be worth including in this bug's scope.

In a cold-start profile of a complex contributors page (Firefox 162, fresh windows-latest VM,
no geometry probes), 292/292 profiler samples containing InitializeFamily had this native chain:

  gfxFontGroup::AddFamilyToFontList(fontlist::Family*, ...)
    [gfx/thebes/gfxTextRun.cpp:2117-2138, BuildFontList loop at :2049-2061]
  <- gfxFontGroup::InitScriptRun / MakeTextRun
  <- nsTextFrame::EnsureTextRun / AddInlinePrefISizeForFlow
  <- nsBlockFrame::PrefISize / nsFlexContainerFrame::ComputeIntrinsicISize
  <- reflow -> RefreshDriver::Tick

There is no CommonFontFallback, GlobalFontFallback, FindSharedFamily or SearchAllFontsForChar on
these stacks: this is explicit initialization of families named in the CSS font-family stack,
not missing-glyph fallback. gfxTextRun.cpp:2121 calls pfl->InitializeFamily(aFamily) directly
while building the font group, and gfx.font_rendering.fallback.async is not consulted there.

This matches jfkthame's comment 39 on bug 1676966: RecvInitializeFamily is expected to remain
for "individual font families that are explicitly referenced from CSS or browser prefs".

Terminology correction from my own earlier notes: 292 is profiler SAMPLE hits, not call count.
The PContent::Msg_InitializeFamily markers give the direct IPC count: 6 transactions on the cold
live-page run (durations 6.7, 0.4, 197.4, 64.2, 0.2, 25.2 ms; total 294.0 ms) vs 6/5 transactions
totaling 4.6/4.3 ms warm. The standalone testcase has 1 transaction / 2 ms. So the cold cost is
the parent's per-transaction work (DirectWrite face enumeration + cmap reads), not a high number
of round trips. Suggested fix direction therefore overlaps this bug's "parent-side prewarm" and
"idle prewarm" options, but the batching option alone has limited upside in this profile.

I am not filing a new bug for this path; please consider whether it belongs in 2052450 alongside
the CommonFontFallback XXX(jfkthame) finding.
```

## 7. English correction for Bug 2104915 (draft — DO NOT POST)

```
Investigation update — correction to the original description (do not post — for review):

The original report described ~88 cv:auto sections / ~82k descendants being laid out in one
uninterrupted ~929ms flush and concluded that content-visibility:auto does not skip off-screen
subtrees during first layout. Further experiments do not support that description for the
attached standalone testcase:

- With the exact repro.html (DIV.cw-part { content-visibility:auto } > table), the skip works:
  87/88 sections report their contain-intrinsic-size placeholder after load; moving every
  section off-screen reduced content-process reflow from 377ms to 7.8ms, while style time stayed
  about the same (~194ms). cv:auto reflows ~6x less than cv:visible in a 18-run alternating
  no-probe benchmark matrix. The table-wrapper gap for cv applied directly to <table> is a
  separate, spec-discussed case (CSSWG #7658) and is not this page's DOM shape.

- The ~929ms flush in my original live-site profile was a main-thread stall, not 929ms of
  layout computation. With native symbols, 923/930 samples in that window are
  gfxPlatformFontList::InitializeFamily -> PContent::Msg_InitializeFamily -> ChannelSend ->
  ZwWaitForAlertByThreadId, and threadCPUDelta totals only 6.6ms. Two earlier flushes in that
  profile were caused by my measurement harness calling getBoundingClientRect and are excluded.

- On fresh GitHub Actions windows runners (cold OS font cache, Firefox 162, no geometry probes),
  the live page showed 6 InitializeFamily IPC markers totaling 294.0ms on the first run versus
  6/5 markers totaling 4.6/4.3ms warm; the standalone repro.html showed only 1 marker / 2.0ms.
  Full native call chains show the live-page calls come from explicit CSS font-family
  initialization (gfxFontGroup::AddFamilyToFontList / BuildFontList) during flex intrinsic
  sizing, not from cv-related reflow or fallback. This behavior is tracked in bug 2052450's
  area; I am not opening a duplicate.

Costs that remain independently measurable on this page: style computation for ~82k
descendants (~300ms; 137,897 elements traversed in one flush) and frame construction for all
descendants regardless of cv (nsCSSFrameConstructor has no content-visibility check). These are
real performance costs, but they are not the 929ms stall and not evidence that cv skipping is
broken for DIV-wrapped tables.

I am not changing the bug status here; this is a factual correction to the description and a
pointer to the separately-tracked font-IPC issue.
```

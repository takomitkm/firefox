# Content-initiated background loader — causal chain

This note links the content-side `StartCmapLoading` requests to the parent-side `LoadCmapsRunnable` that blocked TX3/TX4/TX6. Times are shown in their own process-local clocks.

## Content-side StartCmapLoading markers (`analysis/startcmaploading-markers.json`)

| seq | content clock | direction / phase | meaning |
|---:|---:|---|---|
| -52 | 439.0834 | child sending endpoint (transfer 439.0877–439.1607) | content asks parent to start cmap loading; occurs immediately after TX2 (429.903–430.276) |
| -54 | 470.0556 | child sending endpoint (transfer 470.0890–470.0942) | second request; coincides with TX3 start at 470.078 |

`PContent::Msg_StartCmapLoading` is `async` and `sync: false` at `PContent.ipdl:1613`. Both are from the content process's own `FindFontForChar` / global-fallback path when it encounters a not-fully-initialized family with `gfx.font_rendering.fallback.async` enabled (`gfxPlatformFontList.cpp:1486–1491`, `gfxTextRun.cpp:3182–3187`).

## Parent-side occupancy

- Cross-capture symbolized sampling (`analysis/cross-capture-loadcmaps.json`) places `LoadCmapsRunnable::Run()` samples in `cold_live_1` from parent 1529.5934 ms to 2699.5483 ms (872 samples). Applying the ~1090 ms parent/content offset puts the start near content 439 ms — matching seq -52.
- TX3's parent T2 is 1560.365 ms (content 470.078), so the loader had already been executing for ~31 ms when TX3's request reached the parent transport.
- TX3's parent T4 is 1757.4905 ms: dispatched exactly at a loader run boundary, after 197.125 ms of queueing.
- TX4's parent T2 is 1808.7946 ms, T4 is 1872.8233 ms: again dispatched at the next run boundary after 64.029 ms.
- TX6's T4→T8 is 24.692 ms of actual handler work (24/24 samples in `CreateFontFace`), after which the loader's final cmap work continued to ~1898 ms.

## Interpretation

The same content process that issued the synchronous `InitializeFamily` requests also triggered the background loader asynchronously just moments earlier. This is a self-inflicted head-of-line queue: the content-side fallback search asks the parent to load all cmaps (`StartCmapLoading`, async), the parent runs that as an idle main-thread runnable, and the subsequent synchronous `InitializeFamily` requests queue behind it. The no-JS `repro.html` captures have zero `StartCmapLoading` markers and zero `LoadCmapsRunnable` samples, which is why their dispatch delays are tiny.

## Limitation

The StartCmapLoading markers do not carry family index/name/generation either. Therefore this note proves *that* the background loader was requested by content and *when*, but not *which* family it was processing or whether it was the same family as TX3/TX4/TX6.

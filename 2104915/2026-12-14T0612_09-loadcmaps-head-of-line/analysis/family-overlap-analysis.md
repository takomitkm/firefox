# Family-overlap analysis — TX3/TX4/TX6 vs background LoadCmapsRunnable

## Status: family identity unavailable in existing evidence

Exhaustive profile search (`analysis/runtime-family-identity.json`, `p1-runtime-family-identity.log`) found:
- No `shared-fontlist` / `fontlist-cmap` / `cmapdata` MOZ_LOG output in marker payloads.
- No family index/name/generation fields in the 12 `PContent::Msg_InitializeFamily` markers (payload is only `{"type":"StackMarker"}`).
- 168 "known font name" string-table hits are **CSS fallback-list pref values** (e.g. `Times New Roman, MingLiU...`), not per-family runtime records.
- `meta.configuration` contains no font logging or extra features.

Therefore neither the background family nor the requested family can be named from the current profile. CSS family declarations remain candidates only and are explicitly not used for attribution.

## Match table (identity missing)

| Transaction | Requested family | Background family (`LoadCmapsRunnable`) | Same? | Handler work (T4→T8) |
|---|---|---|---|---|
| TX3 | unknown (index/generation/name not in markers) | unknown | **unknown** | 0.032 ms (proxy window) — effectively none |
| TX4 | unknown | unknown | **unknown** | 0.004 ms — effectively none |
| TX6 | unknown | unknown | **unknown** | 24.692 ms — genuine receiver work (24/24 samples in `CreateFontFace`) |

## What the timing can and cannot say

- TX3/TX4 handler proxies are ~0 ms while the queue delay is 197/64 ms. This is compatible with **Scenario A (same family)** because the family would already be initialized when the handler runs, but also compatible with **Scenario B (different family)** if the handler were a fast no-op for another reason. Near-zero handler time alone cannot distinguish them.
- TX6 is different: it was dispatched ~0.4 ms after T2 and spent 24.7 ms in the handler doing DWrite `CreateFontFace` work. That is genuine work for the *requested* family (or a cascade from the background task's state); again family identity is needed to decide.
- The background task ran from ~1529 to ~1867 parent ms continuously (one family per `Run()`), with TX3 dispatched at 1757.491 and TX4 at 1872.823 — both at run boundaries. This establishes HOL blocking but not family equality.

## Required to decide

Instrument both actors with separate IDs as specified in `instrumentation/LOADCMAPS-DIAGNOSTIC-PLAN.md`:
- background family index/name/generation/initial state/face count/cmap count per `Run()`,
- requested family index/name/generation/aLoadCmaps per IPC,
- thread-local owner attribution on `ReadCMAP`/`CreateFontFace`,
- direct `RecvInitializeFamily` entry/exit markers.

Until then, Scenario A vs B remains an open question; do not infer from CSS or from handler duration.

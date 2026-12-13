# Phase 2 — Font IPC implementation research (mozilla-central 37cde210)

Sources fetched at exact revision `37cde210054934bf909a7b6bb83a4c3e51441d0f`, archived by the
research agent at `C:/Users/takomi/AppData/Local/Temp/bug2104915-src/`. All line numbers below are
from that revision (do NOT trust older line numbers).

## 1. Why InitializeFamily is synchronous; what the parent returns

- `dom/ipc/PContent.ipdl:1544-1545`: `sync InitializeFamily(uint32_t aGeneration, uint32_t aFamilyIndex, bool aLoadCmaps);` — **no `returns(...)` clause**.
- Rationale in IPDL (`:1538-1542`): "content process cannot complete its font-matching until the family is fully populated with Face records. If async, content reflows using fallbacks then has to reflow again once font info becomes available."
- Parent handler: `ContentParent::RecvInitializeFamily` (`dom/ipc/ContentParent.cpp:5732-5739`) → `gfxPlatformFontList::InitializeFamily(uint32_t,uint32_t,bool)` (`gfx/thebes/gfxPlatformFontList.cpp:3207-3228`) → `InitializeFamily(fontlist::Family*,bool)` (`:1962-2018`).
- Parent **writes Face records directly into shared memory** (`GetFacesInitDataForFamily` then `Family::AddFaces`, `:1986-1988`; `SharedFontList.cpp:208-279`). With `aLoadCmaps`, it also calls `fe->ReadCMAP()` for every face (`:1995-2010`) then `SetupFamilyCharMap()` (`:2013-2015`).
- Child reads the just-populated records from its already-mapped shmem. The returned bool is discarded at `:1981`. **The "return value" is shmem data, not IPC payload.**
- Already shared at startup (`PContent.ipdl:1449-1508`): shmem blocks with header + **all family name records** only. Faces, style metadata and cmaps are NOT initially shared (`:1461-1466`: loading all font data at startup is too expensive).
- `Face::mCharacterMap` / `Family::mCharacterMap` are shmem `Pointer`s (`SharedFontList.h:211,346-348`). `IsInitialized() == !mFaces.IsNull()`, `IsFullyInitialized() == IsInitialized() && !mCharacterMap.IsNull()` (`:309-319`).
- Child can publish cmaps via `async SetCharacterMap` (`PContent.ipdl:1564-1565`, handler `ContentParent.cpp:5741-5750` → `gfxPlatformFontList.cpp:3230-3271`), storing bitset in shmem (`:2145-2151`) — avoids duplicate work across processes (`:1480-1482`).

## 2. What triggers RebuildFontList / font-info-updated

- `dom/ipc/PContent.ipdl:769`: `[Priority=mediumhigh] async RebuildFontList(bool aFullRebuild)`. Doc (`:761-768`): parent updated shared font list → all children globally reflow; priority raised to beat vsync messages.
- **Only sender**: `ContentParent::NotifyUpdatedFonts(bool)` (`ContentParent.cpp:5282-5296`) loops live processes and sends `RebuildFontList`; falls back to `SendUpdateFontList` when no shared list.
- Callers of `NotifyUpdatedFonts`:
  1. Font whitelist pref change — `gfxPlatformFontList.cpp:590-596` (`FontWhitelistPrefChanged`), parent-only `:347-352`.
  2. Font-list re-init — `InitFontList()` `:718-866`, at `:821-830` notifies children when parent.
  3. **Async cmap loading finished** — `LoadCmapsRunnable::Run()` `:1640-1648`: `NotifyUpdatedFonts(false)` (non-full: reflow but no shmem remap).
  4. GTK `FcConfig` change — `gfxFcPlatformFontList.cpp:2981-3000` (Linux only).
- **No `WM_FONTCHANGE` → NotifyUpdatedFonts handler on Windows at this revision** (`widget/windows/nsWindow.cpp:995` only a comment). Windows listens for text-quality changes (`gfxWindowsPlatform.cpp:336-339`), not repertoire rebuild. → r1's rebuild on Windows was most likely the **async cmap-load completion** (#3) or an `InitFontList()` rebuild, not a user font install.
- Child: `ContentChild::RecvRebuildFontList` (`ContentChild.cpp:2478-2484`) → `gfxPlatform::UpdateFontList` → `gfxPlatformFontList::UpdateFontList` (`:1156-1178`): full → `InitFontList()` + `RebuildLocalFonts()`; non-full → fallback refresh + `ForceGlobalReflowLocked(FontsChanged|BroadcastToChildren)`.
- `font-info-updated` is **not** IPC: `gfxPlatform::ForceGlobalReflow` (`gfxPlatform.cpp:2099-2116`) notifies observers in the current process; PresShell (`layout/base/PresShell.cpp:882`, `:11140-11144`) handles with `ForceReflowForFontInfoUpdate`. This is the final reflow leg.

## 3. Why background init can miss first layout

- **Startup font-list init thread (parent only)**: `gfxPlatformFontList::Initialize` `:294-313` — created only when `XRE_IsParentProcess() && gfx.font-list-omt.enabled && !InSafeMode()`. Callback `:278-292` calls `InitFontList()`. Children have no such thread; they get shmem blocks at launch (`ContentParent.cpp:2798-2807`, `ContentChild.cpp:681-692`). On Windows/release, `gfx.font-list-omt.enabled` default is **false** (`StaticPrefList.yaml:8151-8157`) → no background init thread at all.
- **`LoadCmapsRunnable`** (`gfxPlatformFontList.cpp:1581-1651`) is an `IdleRunnable`, initializes **one family per idle callback** (`:1623-1635`), re-posts at idle priority. TODO `:1631-1634` says using the deadline would regress perf (bug 1936489).
- `gfxFontInfoLoader` (`gfxFontInfoLoader.h:184-204`): `LoadFontInfo` `:2746-2812` reads face names (and `ReadAllCMAPs` in the non-shared case) in 20 ms timeslices, delay via `gfx_font_loader_delay`.
- Layout races ahead because initial shmem has mostly **uninitialized** families; lazily-needed face/cmaps call `Family::SearchAllFontsForChar` (`SharedFontList.cpp:507-588`) which synchronously calls `InitializeFamily(this,true)` when `mCharacterMap` is null (`:510-521`).
- Async opt-in `gfx.font.rendering.fallback.async` (`GlobalFontFallback` `:1478-1503`) only calls `StartCmapLoadingFromFamily(i)` and skips the family, relying on a later reflow — i.e. async necessarily trades sync stall for second reflow.
- `GetFontListShmBlock` also sync (`:1513-1515`) for the same reflow-blocking reason.

## 4. Requests are serialized within a process, not globally

- UI-thread `InitializeFamily` is **sync** (`:1979-1980`) → serializes concurrent main-thread requests in one content process; each is a full round trip.
- Cross-process: each child can issue its own; IPDL dispatches on parent main thread.
- Non-main-thread callers are bounced to main thread via `InitializeFamilyRunnable` (`:1930-1960`, posted at `:1974-1977`) — this is the Bug 1566333 fix; idempotence guards `:1949-1952` make duplicates no-ops.
- Per-call cost: `GetFacesInitDataForFamily` (platform enumeration) + `AddFaces` shmem bump allocations; with `aLoadCmaps=true` also `ReadCMAP()` per face — comment `:1991-1994` explicitly says this avoids "crippling" per-face DirectWrite file access in child.
- No batching of multiple families per `InitializeFamily` message today.

## 5. Minimal generic batch/prewarm point

**Existing facility**: parent-side `StartCmapLoading(uint32_t generation, uint32_t startIndex)` (`:1666-1684`) + `LoadCmapsRunnable` (`:1581-1651`), which already walks families in index order, skips initialized ones (`:1625-1627`), calls `InitializeFamily(&family,true)` (`:1630`), and coalesces duplicates (`:1675-1679`, `:1598-1603`). Trigger: `StartCmapLoadingFromFamily` (`:1558-1579`) via `async StartCmapLoading` (`PContent.ipdl:1613`, `ContentParent.cpp:5768-5773`), normally once per session (`:1598-1604`). Runs at `EventQueuePriority::Idle` (`:1682`), finishes with `NotifyUpdatedFonts(false)` (`:1647`).

Therefore the minimal safe place for batch/prewarm is this **existing parent-side idle path** (or `InitFontList()` post-setup `:832-857` for startup prewarm). It only prepopulates face/cmap records in shmem, leaves `FindFaceForStyle`/`WSSDistance`/`SearchAllFontsForChar` untouched, and idempotence guards make later sync requests cheap. Must be generation-guarded (`:1615-1617`, `:3215-3217`, `:3281-3283`) and must NOT be a synchronous startup step (`:1461-1466`). Changing `Family`/`Face` metadata or `Families()` order would change matching/fallback; pre-initializing records in place does not.

## 6. Bugs consulted

- **1566333** (RESOLVED FIXED, P2, jfkthame): crash from `SendInitializeFamily` on Stylo threads (early `src:local`). Fix `fe03bafcc156`: don't IPC from Stylo, post to main-thread runnable. Constraint at this revision: `:1974-1977` dispatch; `src:local` can transiently fail until runnable runs (`InitOtherFamilyNamesForStylo` `:908-932`).
- **2058618** (RESOLVED FIXED, sec-moderate, UAF): concurrent `mCharacterMap` raw pointer load vs `TrySetShmemCharacterMap` exchange/release. Fixes `b75d0e2395f3` + `72cbf3bdc9c7` (2026-08-16), uplifted ESR153. Present at this revision: `gfxFontEntry.h:325-350` (`HasCharacter` takes `RefPtr map = GetCharacterMapAddRefed()`; promotion under `AutoWriteLock` at `:338-342`), `:595-618` (`mCharacterMap MOZ_GUARDED_BY(mLock)`), `:620-626` (lock-free atomic check). Any preinit publishing cmaps must respect RWLock + strong ref.
- **2059308** (DUPLICATE of 2058618): documents one-shot-per-face promotion window; cmap publication is async relative to readers. Follow-up **2065346** (FIXED, sec-moderate) closed a residual gap in `GetCharacterMapAddRefed()`.
- **1936489**: why `LoadCmapsRunnable` stays idle-priority (deadline use would regress perf).

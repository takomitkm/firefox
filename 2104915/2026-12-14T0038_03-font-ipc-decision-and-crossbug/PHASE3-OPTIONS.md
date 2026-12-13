# Phase 3 — Optimization strategy evaluation (font IPC stall)

Evidence base: `PHASE2-FONT-IPC-SOURCE.md` (exact revision 37cde210) + r1 symbolized profile.
Key facts constraining every option:
- `sync InitializeFamily` exists to avoid a second reflow — the "return value" is Face/cmap records
  written into the shared-memory font list, not an IPC payload (`PContent.ipdl:1538-1545`).
- The shared list starts with family **names only**; faces/cmaps are lazy (`:1461-1466`).
- `gfx.font-list-omt.enabled` defaults **false on Windows** (`StaticPrefList.yaml:8151-8157`) → no
  startup background font-list init thread in release builds.
- `LoadCmapsRunnable` is the existing generic batch facility (Idle priority, one family/callback,
  generation-guarded, idempotent) and already ends with `NotifyUpdatedFonts(false)`.
- Bug 1566333: IPC only from main thread. Bugs 2058618/2059308/2065346: cmap publication is
  async relative to readers; RWLock + strong ref required.

## A. Batch family initialization (one IPC for several families)

**Files**: `dom/ipc/PContent.ipdl` (new `sync InitializeFamilies(uint32_t generation, uint32_t[] indices, bool loadCmaps)`),
`dom/ipc/ContentParent.cpp` (handler looping `InitializeFamily(index)` in parent),
`gfx/thebes/gfxPlatformFontList.cpp` (`InitializeFamily(Family*,bool)` call site `:1979`),
`ContentChild` shmem read path.

- Removes N round trips → 1 when the first text layout needs several families.
- Data structures: an array of family indices; parent writes all Face records into shmem before replying.
- Memory: no new persistent structures; shmem bump allocations happen in parent as today.
- Thread safety: still sync on content main thread; parent handler on parent main thread; generation
  check once for the batch.
- Fallback correctness: unchanged — same records, same order, same `ReadCMAP()` per face.
- User/dynamic fonts: covered because parent enumerates the live font list.
- **Risk**: API/IPDL change; must keep idempotence and maintain per-family failure semantics
  (missing family must still be reported as uninitialized so fallback picks the next family).

## B. Pre-initialize font metadata (browser process, before content needs it)

**Files**: `gfxPlatformFontList.cpp` `Initialize()` `:294-313` (startup thread), `InitFontList()`
`:718-866`, `ContentParent::SendInitializeFamily` path.

- Merely **moves** IPC earlier (or eliminates it if parent prepopulates shmem before content launch);
  does not remove the parent-side face enumeration / `ReadCMAP()` work.
- Enabling the existing `gfx.font-list-omt.enabled` on Windows is the smallest variant (pref only),
  but it initializes the *shared list structure*, **not** faces/cmaps — may not remove `InitializeFamily`.
- Memory: prepopulating all faces/cmaps for all fonts at startup is explicitly rejected by
  `PContent.ipdl:1461-1466` ("too expensive").
- Tradeoff: startup time vs first-layout stall; cold-boot cost may rise.
- **Risk**: changing which families are pre-initialized can change fallback timing; must keep
  generation guards and not publish cmaps unsafely (bug 2058618).

## C. Reuse existing shared-font-list data (avoid needless IPC)

**Files**: `gfxPlatformFontList.cpp:1962-2018`, `SharedFontList.cpp:507-588`
(`Family::SearchAllFontsForChar`), `gfxFontEntry.h:325-350,595-626`.

- Before sending, check if `Family::IsInitialized()` / `IsFullyInitialized()` already true in shmem
  (the code already does at `:1984,2013` and `AddFaces` guards at `SharedFontList.cpp:210-213`) —
  so this is largely already done.
- Bug 1566333's runnable re-check (`:1949-1952`) already avoids duplicates.
- Remaining win is small unless the initial shmem is enriched with more face metadata (→ option B).
- **Risk**: reading shmem records without generation guard can use stale data after rebuild
  (`:3215-3217`, `:3281-3283`).

## D. Improve existing background font initialization

**Files**: `gfxPlatformFontList.cpp:1581-1684` (`LoadCmapsRunnable`, `StartCmapLoading`),
`PContent.ipdl:1598-1613` (`StartCmapLoading`), `GlobalFontFallback` `:1478-1503`.

- Make the idle cmap loader start earlier / work ahead: e.g. at `InitFontList()` post-setup
  (`:832-857`) trigger `StartCmapLoading(0)` for a bounded prefix of families, and/or raise its
  priority from Idle to a low-but-not-idle queue during initial load.
- Does **not** remove the sync guarantee — it makes the sync call a no-op when the family was
  pre-populated. `NotifyUpdatedFonts(false)` already triggers a single reflow when done.
- Memory: only the families touched are added to shmem; bounded.
- Fallback correctness: unchanged (records only); generation-guarded; idempotent.
- Thread safety: respects RWLock/strong-ref requirements because cmaps are published through the
  existing `Family::AddFaces` / `SetupFamilyCharMap` path.
- **Risk**: bug 1936489 — the runnable deliberately uses Idle priority; raising priority can regress
  perf. Must be measured, not assumed.

## Recommendation

Option **D** (bounded, earlier `StartCmapLoading` on the existing idle path, generation-guarded)
is the smallest generic change that does not alter font selection or IPC semantics. Option **A**
is a larger IPDL change with clearer round-trip savings but more surface area. Option **B** as a
pref-only experiment on Windows is worth measuring first because it is zero-code.

No patch is written until the GHA cold-font matrix confirms the stall and the chosen option is
shown to reduce it without changing selected fonts.

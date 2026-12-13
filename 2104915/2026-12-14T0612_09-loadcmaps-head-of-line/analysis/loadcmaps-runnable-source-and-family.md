# LoadCmapsRunnable — exact source semantics at REV `37cde210054934bf909a7b6bb83a4c3e51441d0f`

READ-ONLY source trace. All line numbers are from the archived exact-REV corpus at
`S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/`. No source was modified.

## File digests (SHA-256, archived corpus)

| File | SHA-256 |
|---|---|
| `gfx/thebes/gfxPlatformFontList.cpp` | `3c719c866fbe08637aee4a8f2a057b2cc84e01dabcc953ffbbc5964e5c7b6697` |
| `gfx/thebes/gfxPlatformFontList.h` | `86dc0a8e4dc52b3739136bc588e23a66d8df3d830507eb076bc8550aed5108b9` |
| `gfx/thebes/SharedFontList.cpp` | `58a13fc4f4a2472c295ccff8843f9b230fec2db92fea664f9b1c9cdfdc51158f` |
| `gfx/thebes/SharedFontList.h` | `d84c998bb52240571b4051b1a671dbf143b04e9ea35114bec5106c9160b3989b` |
| `gfx/thebes/gfxDWriteFontList.cpp` | `0997d445635d2f22a38eea86e29dd28abafdf739b942cd738f4ea04bc769e78c` |
| `gfx/thebes/gfxTextRun.cpp` | `69db6be76e05136d0a55afe4d7063112b3b44d5334aa8b44bffc11b519a37947` |
| `gfx/thebes/gfxPlatform.cpp` | `5a3b8261e2ee1d084d84902e866d3e94cb67ed2ba38efe40e667ba497370ffdd` |

## 1. Definition location and class declaration

`LoadCmapsRunnable` is a local class, defined entirely inside `gfxPlatformFontList.cpp:1581-1660`
(not in a header). It is forward-declared as `class LoadCmapsRunnable;` in
`gfxPlatformFontList.h:180`, and held by an owning `RefPtr<LoadCmapsRunnable> mLoadCmapsRunnable;`
at `gfxPlatformFontList.h:1127`.

Class declaration essentials (`gfxPlatformFontList.cpp:1581-1660`):

- `class LoadCmapsRunnable final : public IdleRunnable` (`:1581`)
- Constructor `LoadCmapsRunnable(uint32_t aGeneration, uint32_t aFamilyIndex)` (`:1583-1587`), which
  initializes `mGeneration`, `mStartIndex = aFamilyIndex`, and `mIndex = aFamilyIndex`.
- `void SetDeadline(TimeStamp aDeadline) override { mDeadline = aDeadline; }` (`:1589`).
- `void MaybeResetIndex(uint32_t aFamilyIndex)` (`:1598-1603`).
- `NS_IMETHOD Run() override` (`:1605-1651`).
- Private destructor and members: `mGeneration`, `mStartIndex`, `mIndex`, `mDeadline` (`:1653-1659`).

`IdleRunnable` itself is `class IdleRunnable : public DiscardableRunnable, public nsIIdleRunnable`
(`xpcom/threads/nsThreadUtils.h:450-461`).

## 2. Which method schedules it

Only `gfxPlatformFontList::StartCmapLoading(uint32_t aGeneration, uint32_t aStartIndex)`
(`gfxPlatformFontList.cpp:1666-1684`) constructs and dispatches a `LoadCmapsRunnable`:

- `:1668` release-asserts parent process (`MOZ_RELEASE_ASSERT(XRE_IsParentProcess())`).
- `:1669-1674` rejects stale generation or app-shutdown-confirmed.
- `:1675-1679` if `mLoadCmapsRunnable` already exists, calls `MaybeResetIndex(aStartIndex)` and
  returns rather than creating a second runnable.
- `:1681` `mLoadCmapsRunnable = new LoadCmapsRunnable(aGeneration, aStartIndex);`
- `:1682-1683` `NS_DispatchToMainThreadQueue(do_AddRef(mLoadCmapsRunnable), EventQueuePriority::Idle);`

`StartCmapLoadingFromFamily(uint32_t aStartIndex)` (`gfxPlatformFontList.cpp:1558-1579`) is the
front-end used by arbitrary processes. It locks `mLock`, applies the `mStartedLoadingCmapsFrom`
"already started at this-or-earlier index" guard (`:1560-1565`), then on the main thread either calls
`StartCmapLoading(...)` directly in the parent (`:1570-1571`) or sends the async IPDL message in a
content process (`:1572-1574`); off-main-thread it dispatches `StartCmapLoadingRunnable` to the main
thread (`:1577`). `StartCmapLoadingRunnable::Run()` (`:1530-1556`) repeats the generation/process
decision on the main thread: parent calls `StartCmapLoading`, child sends `SendStartCmapLoading`.

So: `StartCmapLoadingFromFamily` is the request entry point in any process; the actual
`LoadCmapsRunnable` is created only by `StartCmapLoading`, only in the parent.

## 3. Which process creates it

The **parent (browser) process only**. Two independent guarantees:

- `StartCmapLoading` begins with `MOZ_RELEASE_ASSERT(XRE_IsParentProcess())`
  (`gfxPlatformFontList.cpp:1668`).
- The parent-side IPDL receiver `ContentParent::RecvStartCmapLoading` (`dom/ipc/ContentParent.cpp:5768-5774`)
  calls `fontList->StartCmapLoading(aGeneration, aStartIndex)` on receipt of the child's async
  message. The child never constructs the runnable; it only sends `StartCmapLoading`, an
  `async StartCmapLoading(uint32_t aGeneration, uint32_t aStartIndex);` message
  (`dom/ipc/PContent.ipdl:1613`).

The IPDL comment at `PContent.ipdl:1598-1612` states its purpose: ask the parent to load all font
cmaps for an exhaustive fallback search; when finished the parent triggers global reflow via
`NotifyUpdatedFonts(false)`.

## 4. Which thread executes it

The **parent process GeckoMain thread**. Evidence:

- Both dispatch sites use `NS_DispatchToMainThreadQueue(..., EventQueuePriority::Idle)`
  (`gfxPlatformFontList.cpp:1682-1683` initial; `:1642` repost).
- `InitializeFamily` requires main thread (or the dedicated font-list init thread) before doing
  real work: `if (!NS_IsMainThread() && (!sInitFontListThread || !IsInitFontListThread()))`
  dispatches `InitializeFamilyRunnable` to main and returns (`:1974-1977`). In the parent's
  `LoadCmapsRunnable::Run()` we are already on GeckoMain, so this branch is not taken.
- The runnable itself does no thread-affinity check, but its dispatch target fixes the thread.

## 5. How the next family index is selected (`mIndex` / `mStartIndex` / `MaybeResetIndex`)

State (`:1583-1587`, `:1656-1659`):

- `mStartIndex`: the original (or lowered) start of the scan range.
- `mIndex`: the current cursor, advanced on each loop iteration.
- `mDeadline`: not used for scheduling decisions (see §11).

`Run()` (`:1605-1651`):

- `:1618-1621` `numFamilies = list->NumFamilies(); if (mIndex >= numFamilies) return NS_OK;`
- `:1623` `while (mIndex < numFamilies) {`
- `:1624` `auto& family = families[mIndex++];` — the cursor advances **before** any work.
- `:1625-1628` skip (`continue`) if `family.IsFullyInitialized()`.
- `:1630` `(void)pfl->InitializeFamily(&family, true);` — fully initialize this one family.
- `:1635` `break;`

`MaybeResetIndex(uint32_t aFamilyIndex)` (`:1598-1603`) only moves the cursor **backwards**:

```
if (aFamilyIndex < mStartIndex) { mStartIndex = aFamilyIndex; mIndex = aFamilyIndex; }
```

It never advances. The comment (`:1591-1597`) explains that a new request starting earlier in
the list must be covered; already-processed families are skipped quickly in `Run()` because they
are now `IsFullyInitialized()`. This is safe because `Run()` processes in increasing index order:
a later request (larger index) is already covered by the current or future scan range; an earlier
one requires rewinding. Note the cursor may be rewound to an index that was already passed (e.g.,
currently at `k+1`, new request with index `j < mStartIndex <= k` sets `mIndex = j`), which
re-scans families `j..k` but they are skipped cheaply via the `IsFullyInitialized()` check.

Next-family selection after a `Run()` completes one family:

- `:1640` if `mIndex < numFamilies`, repost self to idle queue (`:1641-1642`), so the next `Run()`
  resumes at the current `mIndex`.
- `:1643-1648` otherwise finish: cancel the task, `InitializeCodepointsWithNoFonts()`, and
  `ContentParent::NotifyUpdatedFonts(false)`.

## 6. How an uninitialized family is decided (`IsFullyInitialized` / `IsInitialized`)

Definitions in `SharedFontList.h:309-319`:

- `bool IsInitialized() const { return !mFaces.IsNull(); }` (`:312`) — faces have been populated;
  character maps may still be missing.
- `bool IsFullyInitialized() const { return IsInitialized() && !mCharacterMap.IsNull(); }`
  (`:317-319`) — faces **and** the family-level union character map are present, so the family can
  be searched without triggering IPC.

`LoadCmapsRunnable::Run()` uses `IsFullyInitialized()` (`:1625`) as the skip criterion: any family
with either faces or family cmap missing is a candidate for `InitializeFamily(&family, true)`.

Related invariants:

- `Family::NumFaces()` and `Family::Faces()` assert `IsInitialized()` (`SharedFontList.h:291-299`).
- `Family::AddFaces()` (`SharedFontList.cpp:208-294`) populates `mFaces`, `mFaceCount`, and each
  face's cmap from `Face::InitData::mCharMap` when present (`:270-272`, `:277-278`).
- `Family::SetupFamilyCharMap()` (`SharedFontList.cpp:638-...`) builds the family union cmap and
  calls/requests `SetupFamilyCharMap` in children; the parent sets `mCharacterMap` there. This is
  invoked from `gfxPlatformFontList::InitializeFamily` when `aLoadCmaps && IsInitialized()`
  (`gfxPlatformFontList.cpp:2013-2015`).
- The `IsInitialized()`-vs-`IsFullyInitialized()` distinction is documented in
  `gfxPlatformFontList.h:426-430`: even when `IsInitialized()` is true, calling
  `InitializeFamily(..., aLoadCmaps=true)` is meaningful to load cmaps.

## 7. What causes a cmap-loading request

Two call sites in the archived corpus, both gated by the pref
`StaticPrefs::gfx_font_rendering_fallback_async()` (pref name `gfx.font_rendering.fallback.async`)
and `!XRE_IsParentProcess()`:

1. `gfxPlatformFontList::FindFontForChar` / global fallback loop
   (`gfxPlatformFontList.cpp:1481-1499`). For each CSS-visible family `i`, when
   `!family.IsFullyInitialized()` and pref+non-parent hold, it calls
   `StartCmapLoadingFromFamily(i)` and **skips the family for now**, continuing the search
   (`:1486-1491`: "Start loading all the missing charmaps; but this is async, so for now we just
   continue, ignoring this family."). Otherwise it calls `family.SearchAllFontsForChar(...)`
   (`:1493`).

2. `gfxFontGroup::FindFallbackFaceForChar(fontlist::Family*, ...)` (`gfxTextRun.cpp:3174-3196`):
   if `!aFamily->IsFullyInitialized()` and pref+non-parent, call
   `pfl->StartCmapLoadingFromFamily(aFamily - list->Families())` and return `nullptr`
   (`:3182-3187`); otherwise perform the synchronous `SearchAllFontsForChar` (`:3190`).

The underlying trigger is that `Family::SearchAllFontsForChar` (`SharedFontList.cpp:507-588`) reads
`mCharacterMap` and, if null, synchronously calls
`gfxPlatformFontList::PlatformFontList()->InitializeFamily(this, true)` (`:509-522`). In a child
process that becomes a **sync `PContent::InitializeFamily` IPC** (`gfxPlatformFontList.cpp:1978-1981`),
with the comment (`:1991-1994`) that loading all cmaps at once in the parent reduces IPC traffic and
"content-process file access overhead, which is crippling for DirectWrite on Windows." The async
pref path exists to avoid that synchronous round trip during fallback, deferring the work to a
parent idle task.

`StartCmapLoadingFromFamily`'s dedup guard (`:1560-1565`) means only the **earliest** requested
index matters: once `mStartedLoadingCmapsFrom` is set to `aStartIndex`, later requests with index
`>=` it are ignored. On font-list rebuild, that sentinel resets to `0xffffffffu`
(`gfxPlatformFontList.cpp:759-760`, header default `:1128`), and on a non-rebuild
`FontsChanged/RebuildFontList(false)` notification, if the sentinel is set, the parent calls
`InitializeCodepointsWithNoFonts()` and triggers a global reflow, then resets it
(`:1163-1176`).

## 8. How the next family is chosen

There is no priority or query-dependent re-ordering. The next family is simply the next index in
the shared font list's `Families()` array: `mIndex` is initialized to `aStartIndex`, incremented
once per examined entry (`:1624`), and any family already `IsFullyInitialized()` is skipped
(`:1625-1628`). The first non-fully-initialized family encountered is initialized and the loop
breaks (`:1630-1635`). The only external influence on the range is `MaybeResetIndex`, which can
lower `mStartIndex`/`mIndex` when a new request begins earlier in the list (`:1598-1603`).

## 9. Exactly one family per `Run()` — confirmed

Confirmed. `Run()` contains exactly one `break` at `:1635`, immediately after the single
`InitializeFamily(&family, true)` call at `:1630`, and no other `InitializeFamily` call in the
loop body. The `continue` at `:1627` only skips already-initialized families. The comment at
`:1637-1639` confirms: "If there are more families to initialize, post ourselves back to the idle
queue handle the next ones". Therefore each `Run()` invocation performs at most one family's
`InitializeFamily(..., aLoadCmaps=true)` operation, with any number of cheap skips beforehand.

Important nuance: one `InitializeFamily(..., true)` can itself touch **multiple faces** of that
family. In the parent, `InitializeFamily` either calls `GetFacesInitDataForFamily` +
`AddFaces` (`:1984-1988`) or, when faces exist but cmaps are missing, loops over
`aFamily->NumFaces()` calling `CreateFontEntry(face, aFamily)->ReadCMAP()` for each face with a
null cmap (`:1995-2010`), then `SetupFamilyCharMap` (`:2013-2015`). On Windows,
`gfxDWriteFontList::GetFacesInitDataForFamily` (`gfxDWriteFontList.cpp:1456-1539`) loops over
`family->GetFontCount()` (`:1470`) and, with `aLoadCmaps == true`, calls
`dwFont->CreateFontFace(...)` and `TryGetFontTable(kCMAP, ...)` + `gfxFontUtils::ReadCMAP(...)`
for each face (`:1497-1517`). So "one family per Run" is not "one face per Run".

## 10. How it reposts

- `:1640-1642`: if `mIndex < numFamilies`, reset `mDeadline = TimeStamp();` and
  `NS_DispatchToMainThreadQueue(do_AddRef(this), EventQueuePriority::Idle);` — the same runnable
  object is re-dispatched to the idle queue.
- `:1643-1648`: otherwise, under `pfl->Lock()`: `CancelLoadCmapsTask()`,
  `InitializeCodepointsWithNoFonts()`, `dom::ContentParent::NotifyUpdatedFonts(false)`, unlock.
  `NotifyUpdatedFonts(false)` sends `RebuildFontList(false)` to all live content processes
  (`dom/ipc/ContentParent.cpp:5282-5288`), which on the child triggers a full font-list rebuild in
  place via `ContentChild::RecvRebuildFontList` (`dom/ipc/ContentChild.cpp:2478`).
- Initial dispatch is the same idle-queue API (`gfxPlatformFontList.cpp:1682-1683`). No delay or
  timeout is used; `NS_DispatchToMainThreadQueue` is declared at
  `xpcom/threads/nsThreadUtils.h:155-156`.

## 11. Idle priority and deadline

- `SetDeadline(TimeStamp aDeadline)` is overridden at `gfxPlatformFontList.cpp:1589` to store the
  value in `mDeadline`.
- `mDeadline` is **not used for any control-flow decision**. The only other references are:
  - `:1631-1634`, an explicit TODO: "It'd make sense to use mDeadline here to determine whether we
    can do more work, but that is surprisingly a performance regression in practice, see bug
    1936489. Investigate if we can be smarter about this."
  - `:1641`, `mDeadline = TimeStamp();` before each repost.
  - `:1659`, the member declaration.
- Consequently, exactly one family is initialized per `Run()` regardless of how much idle time
  remains; the deadline does not cause additional families to be processed nor stop work early.

Idle-queue priority is a *scheduling* property of the dispatch, not a property of `Run()`'s body:
both the initial dispatch and the reposts specify `EventQueuePriority::Idle`
(`gfxPlatformFontList.cpp:1642`, `:1682-1683`). `IdleRunnable` inherits `nsIIdleRunnable`
(`xpcom/threads/nsThreadUtils.h:450-461`); the queue's `SetDeadline`/`SetTimer` call is what would
normally hand the runnable an idle deadline (documented at `:158-183`), but this runnable only
records it.

## 12. Does it check pending high-priority messages during execution?

**No.** `LoadCmapsRunnable::Run()` (`gfxPlatformFontList.cpp:1605-1651`) contains no call to
`NS_ProcessNextEvent`, no IPC pump/peek, no `MessageChannel` call, and no yield/back-off of any
kind between entry and return. The only checks are: shutdown phase (`:1606`), shared font list
present (`:1610-1614`), generation match (`:1615-1617`), index in range (`:1618-1621`), and family
already fully initialized (`:1625`). It then runs `InitializeFamily(&family, true)` to completion
(`:1630`) and decides whether to repost (`:1640-1648`). Incoming IPC cannot be serviced by the
same GeckoMain thread until `Run()` returns to the event loop.

## 13. Internal yielding points inside `InitializeFamily`

**None at the runnable level.** `InitializeFamily(fontlist::Family*, bool)`
(`gfxPlatformFontList.cpp:1962-2018`) is a straight-line function on the main thread:

- `:1964-1973` validate list/family.
- `:1974-1977` off-main-thread dispatch to `InitializeFamilyRunnable` — not reached from
  `LoadCmapsRunnable::Run()`, which is on main.
- `:1978-1982` content-process sync IPC — not reached, parent only.
- `:1984-1988` populate faces via `GetFacesInitDataForFamily` + `AddFaces`; or
- `:1995-2010` for already-initialized families with `aLoadCmaps=true`, loop all faces calling
  `CreateFontEntry(...)->ReadCMAP()`;
- `:2013-2015` `SetupFamilyCharMap`;
- `:2017` return.

There is no event-loop spin, no yield, no deadline check, and no per-face bail-out. The loops at
`:1997` and `gfxDWriteFontList.cpp:1470` run for all faces of the chosen family, even if that takes
hundreds of milliseconds (see `analysis/directwrite-blocking-attribution.md` in this workspace:
observed stacks inside `CreateFontFace` / `CopyFontTable` during this runnable).

## 14. Cancellation and generation checks

- **Generation**: `LoadCmapsRunnable::Run()` compares `mGeneration != pfl->GetGeneration()` and
  returns `NS_OK` (`:1615-1617`). `StartCmapLoading` also rejects a stale generation before
  creating the runnable (`:1669-1671`), as do the IPDL receivers (`ContentParent.cpp:5768-5774`
  delegates to `StartCmapLoading`; `gfxPlatformFontList::InitializeFamily(uint32,uint32,bool)` at
  `:3207-3228` checks `:3215`). `GetGeneration()` returns the cached
  `mFontListGeneration` (`gfxPlatformFontList.h:686`), updated from the shared list header in
  `InitFontList` (`gfxPlatformFontList.cpp:832-835`). A rebuild also calls
  `CancelLoadCmapsTask()` (`:759`).
- **Explicit cancellation function**: `gfxPlatformFontList::CancelLoadCmapsTask()`
  (`:1662-1664`) is just `mLoadCmapsRunnable = nullptr;`. It does not call any
  `nsICancelableRunnable::Cancel()` and does not remove an already-queued event from the event
  queue. `LoadCmapsRunnable` is an `IdleRunnable` (a `DiscardableRunnable`), **not** a
  `CancelableIdleRunnable`, so it has no `Cancel()` override. Practical effect: dropping the
  parent's strong reference does not necessarily prevent a runnable already queued on GeckoMain
  from running; the `mGeneration` check is the correctness guard if that happens (the list was
  rebuilt, so the generation changed). Because the queued runnable holds `do_AddRef(this)` on
  dispatch, it also survives `mLoadCmapsRunnable = nullptr`.
- **Where cancellation is called**: on font-list reinitialization (`gfxPlatformFontList.cpp:759`,
  alongside `mStartedLoadingCmapsFrom = 0xffffffffu` at `:760`) and on successful completion of
  the whole scan, from within `Run()` itself under the font-list lock (`:1644-1645`).
- **Shutdown**: both `StartCmapLoading` (`:1672-1674`) and `Run()` (`:1606-1608`) check
  `AppShutdown::IsInOrBeyond(ShutdownPhase::AppShutdownConfirmed)`.
- **Dedup**: `StartCmapLoading` refuses to create a second runnable while `mLoadCmapsRunnable`
  is non-null (`:1675-1679`); `StartCmapLoadingFromFamily` separately suppresses duplicate
  requests via `mStartedLoadingCmapsFrom` (`:1560-1565`).

## Runtime observability: what the profile/logging can and cannot reveal

### Instrumentation present at REV

- **Native profiler label**: `AUTO_PROFILER_LABEL("gfxDWriteFontEntry::ReadCMAP", GRAPHICS);`
  in `gfxDWriteFontList.cpp:506`. This labels the cmap-read span on whatever thread executes it,
  but carries **no family identity, index, generation, face count, or cmap-operation count**.
- **IPDL stack markers**: IPC messages appear as `PContent::Msg_InitializeFamily` stack markers
  when the `ipcmessages` profiler feature is enabled; the recorded payload for those markers in
  the archived capture is only `{"type": "StackMarker"}`. There is no IPDL payload field for
  family index/name/generation in the profiler marker itself (`dom/ipc/PContent.ipdl:1544-1545`
  declares only `aGeneration`, `aFamilyIndex`, `aLoadCmaps` as message arguments, and none are
  streamed into the profiler marker by `MessageChannel.cpp:1069-1092, 1706`).
- **MOZ_LOG modules** (`gfxPlatform.cpp:2139-2168`): `fontlist`, `fontinit`, `textrun`,
  `textrunui`, `cmapdata`, `textperf`, `fontquery`. Macros are at
  `gfxPlatformFontList.cpp:59-70`, `SharedFontList.cpp:16-18`, `gfxDWriteFontList.cpp:46-57`.
  Relevant lines:
  - `SharedFontList.cpp:1056-1057`: `(shared-fontlist) family %u (%s)` — emitted once per family
    at font-list construction, with index and name. This is a **font-list build log**, not a
    log of which family `LoadCmapsRunnable` is initializing now.
  - `SharedFontList.cpp:280-293`: `(shared-fontlist) family (%s) added face (%s) index %u, weight ...`
    — emitted from `Family::AddFaces()` when faces are populated; includes family display name and
    per-face descriptor/index/weight/style/width, but **no generation, no runnable identity, and
    no explicit cmap-operation counter**.
  - `gfxDWriteFontList.cpp:569-571`: `(fontlist-cmap) name: %s, size: %zu hash: %8.8x%s` — emitted
    from `gfxDWriteFontEntry::ReadCMAP()` after a cmap is read; identifies the **face** by name and
    gives cmap size/hash. `gfxDWriteFontList.cpp:572-576` optionally dumps the whole cmap under
    the `cmapdata` module. Again, there is no family index, generation, face count, or association
    to a `LoadCmapsRunnable` vs a synchronous IPC handler.
  - `gfxDWriteFontList.cpp:1946-1973` and `gfxPlatformFontList.cpp:2801-2856, 3104-3134`:
    `(fontinit)` startup/loader timing logs with family counts and durations, not per-family
    async-cmap identity.

### What the current GHA profile actually contains

Established by the earlier analysis in this investigation workspace
(`analysis/runtime-family-identity.json`, `analysis/p1-runtime-family-identity.log`,
`analysis/family-overlap-analysis.md`, `analysis/cross-capture-loadcmaps.json`):

- The capture that was analyzed (`profile-cold_live_1.json`, SHA-256
  `144ba5110418696dfcba63b614d9f7053725dfce6fba50a10e275b5961daadb3`, profiler meta features
  `js, seqstyle, stackwalk, ipcmessages, processcpu`) has **no `shared-fontlist` / `fontlist-cmap`
  / `cmapdata` MOZ_LOG output** in marker payloads — MOZ_LOG was not enabled/captured.
- The only font-related markers are **12 `PContent::Msg_InitializeFamily` stack markers** on
  `proc6/t0:GeckoMain:7960`, each with payload `{"type":"StackMarker"}` — i.e., **no family
  index, no family name, no generation, no `aLoadCmaps` flag, no face count**.
- 168 "font name" string-table hits are **CSS fallback-list pref values** (e.g.
  `Times New Roman, MingLiU, ...`, `Segoe UI, Tahoma, Arial`). They are not runtime
  `fontlist::Family` records and cannot identify the family being initialized by either actor.
- Cross-capture sampling found `ReadCMAP` samples (358/50/100 in cold-live runs) but
  `loadcmaps_time_range: null` — the stack samples can show `ReadCMAP` happening, but there is no
  marker payload or native frame that carries family identity.
- `meta.configuration` has no font logging or extra features enabled.

**Precise conclusion:** the current GHA profile has **NO family identity** for either the
background `LoadCmapsRunnable::Run()` family or the synchronous `InitializeFamily` request. It
cannot reveal family name, family index, generation, face count, initialization state transitions,
or cmap-operation count for a given run. Native stack markers only show *that*
`ReadCMAP`/`CreateFontFace` ran, not *for which family* nor *under which actor*. Family identity
must **not** be guessed from CSS declarations in the page or pref string values; the plan in
`instrumentation/LOADCMAPS-DIAGNOSTIC-PLAN.md` exists precisely because this evidence is missing.

### Minimum instrumentation required (to be done in a separate diagnostic build; not done here)

To make the seven requested dimensions observable, add profiler markers (or equivalent typed
markers) at these sites, with a thread-local "current actor" tag so low-level cmap work can be
attributed:

1. **Family identity/index/generation/initial state/face count** — in
   `LoadCmapsRunnable::Run()` just before and after `gfxPlatformFontList.cpp:1630`:
   emit `loadTaskRunId`, `mGeneration`, `mIndex`, `family.Key()/DisplayName().AsString(list)`,
   `family.IsInitialized()`, `family.IsFullyInitialized()`, and `family.NumFaces()` if initialized.
   `SharedFontList.h:288` (`Index()`), `:291-294` (`NumFaces()`), `:309-319` (state predicates),
   and `SharedFontList.cpp:1056-1057` / `:280-293` show the data is available at REV.
2. **Cmap-operation count** — increment a per-run counter around each
   `gfxDWriteFontEntry::ReadCMAP()` (`gfxDWriteFontList.cpp:505-579`) and
   `CreateFontFace`/`TryGetFontTable` (`:1497-1517`), using the thread-local `loadTaskRunId` to
   associate operations with the runnable vs a sync IPC handler.
3. **Requested family identity** — in `ContentParent::RecvInitializeFamily`
   (`dom/ipc/ContentParent.cpp:5732-5739`) and/or
   `gfxPlatformFontList::InitializeFamily(uint32_t,uint32_t,bool)`
   (`gfxPlatformFontList.cpp:3207-3228`): emit request id, generation, family index, resolved
   family name, `aLoadCmaps`, and before/after init state. The IPDL payload already carries
   generation and index; the profiler marker does not, so it must be added explicitly.
4. **Entry/exit and owner attribution** — direct markers at `RecvInitializeFamily` entry/exit and
   at `MessageChannel::DispatchMessage` (`ipc/glue/MessageChannel.cpp:1685-1751`) with seqno and
   side, plus child send/receive markers, so the queue delay is measured rather than proxied from
   endpoint markers.

Without this, Scenario A (sync request hits the same family the background runnable is currently
initializing, so the handler is a near no-op) and Scenario B (different family, head-of-line
blocking) remain indistinguishable; see `analysis/family-overlap-analysis.md`.

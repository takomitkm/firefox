# Source receiver and cmap analysis — Firefox Bug 2104915, pinned revision `37cde210054934bf909a7b6bb83a4c3e51441d0f`

Status: source-level analysis, read-only with respect to original evidence. All line numbers below are for Mozilla Central node `37cde210054934bf909a7b6bb83a4c3e51441d0f` (henceforth **REV**).

## Source provenance and important availability notes

- The pinned revision is corroborated by:
  - `S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/source/central/REV.txt:1` containing exactly `37cde210054934bf909a7b6bb83a4c3e51441d0f`.
  - `S:/apps/llm/agentwork/.tmp/fontipc-investigation-a/src-verify/manifest.txt:36,64,78` showing a mozilla-central files manifest for the same node, including `/gfx/thebes/`.
  - SHA-256 equality between the small archived corpora and pinned raw-file bytes for `gfxFont.cpp`, `gfxFont.h`, `gfxPlatformFontList.cpp`, `gfxTextRun.cpp`, `StaticPrefList.yaml`, `SharedFontList.cpp`, `SharedFontList.h`, `gfxDWriteFontList.cpp`, `gfxDWriteFonts.cpp`.
- The original smaller archives do **not** contain `dom/ipc/ContentParent.cpp`, `ContentParent.h`, or `PContent.ipdl`; they contain prior analysis files that identify the receiver. For this investigation those three files, plus the supporting IPC/IPDL files, were retrieved at the exact same REV from `hg.mozilla.org/mozilla-central/raw-file/REV/...`, into `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/`. No current-central content was substituted.
- `gfx/thebes/gfxFontGroup.cpp` is **not available at REV**; the archived copy is a one-line error stub (`not found in manifest`). It is therefore not cited as source evidence.
- "Firefox 162 source" is not available as a complete local checkout. What is available and verified is the exact REV source for the files cited below. That distinction matters: this report does not claim full Firefox 162 tree coverage.

## Bottom-line answers to the ten questions

1. **Actual parent receiver implementation**: `ContentParent::RecvInitializeFamily`, `dom/ipc/ContentParent.cpp:5732-5739`; declaration `dom/ipc/ContentParent.h:1182-1184`. It is the only `RecvInitializeFamily` in the pinned tree. Generated message name is `PContent::Msg_InitializeFamily`, derived from IPDL `sync InitializeFamily(...)` at `dom/ipc/PContent.ipdl:1544-1545`; IPDL naming rules are visible in `ipc/ipdl/ipdl/lower.py:211-218,1086-1087,4774-4795,5263-5278`.

2. **Thread**: browser-process **GeckoMain / PContent IPDL main worker thread**, not a font/IPDL background worker. Evidence: `PContent` has no per-message thread annotation (`dom/ipc/PContent.ipdl:511-512`); generic IPDL dispatch invokes `OnMessageReceived` on the channel's worker thread (`ipc/glue/MessageChannel.cpp:1685-1724,1753-1778`); `ContentParent::RecvInitializeFamily` itself has no custom dispatch. The inner `gfxPlatformFontList::InitializeFamily(fontlist::Family*, bool)` only avoids dispatch when `NS_IsMainThread()` or the REV font-list-init thread (`gfxPlatformFontList.cpp:1974-1977`), which is consistent with the IPC receiver running on the main worker thread. Caveat: no explicit `MOZ_ASSERT(NS_IsMainThread())` exists inside `RecvInitializeFamily` itself.

3. **Call chain into font initialization**: see the exact call graph below. In short: IPDL → `ContentParent::RecvInitializeFamily` → `gfxPlatformFontList::PlatformFontList()` → `gfxPlatformFontList::InitializeFamily(uint32_t generation, uint32_t familyIndex, bool aLoadCmaps)` → validation → `gfxPlatformFontList::InitializeFamily(fontlist::Family*, bool)`.

4. **Font-list generation and family-index validation**: `gfxPlatformFontList.cpp:3215-3224` rejects stale generation (`GetGeneration() != aGeneration`), shutdown, and `aFamilyIndex >= list->NumFamilies()`. `NumFamilies()` reads `Header::mFamilyCount` (`SharedFontList-impl.h:169-174,218-230`); `GetGeneration()` reads `Header::mGeneration` (`SharedFontList-impl.h:200,218-226`), while `gfxPlatformFontList::GetGeneration()` returns cached `mFontListGeneration` (`gfxPlatformFontList.h:686,1130-1131`), updated by `InitFontList()` (`gfxPlatformFontList.cpp:832-835`).

5. **Family initialization data generation and publication**: for an uninitialized family, `gfxPlatformFontList.cpp:1984-1988` calls `GetFacesInitDataForFamily(aFamily, faceList, aLoadCmaps)` then `aFamily->AddFaces(list, faceList)`. On Windows, `gfxDWriteFontList.cpp:1456-1539` enumerates `IDWriteFontFamily` faces, skips simulated faces and Meiryo italics, obtains PS names, optionally cmap data, and appends `fontlist::Face::InitData`. `Family::AddFaces` allocates shared-memory pointers, constructs `Face` records, sets face charmap if supplied, and finally publishes by storing `mFaces`/`mFaceCount` (`SharedFontList.cpp:208-294`, `SharedFontList.h:164-193`).

6. **What `aLoadCmaps` controls — exact declaration and implementation**:
   - IPDL has no default: `sync InitializeFamily(uint32_t aGeneration, uint32_t aFamilyIndex, bool aLoadCmaps);` (`PContent.ipdl:1544-1545`). The value is explicitly transmitted from content.
   - Parent generation overload has no default: `void InitializeFamily(uint32_t aGeneration, uint32_t aFamilyIndex, bool aLoadCmaps);` (`gfxPlatformFontList.h:433-434`; implementation `gfxPlatformFontList.cpp:3207-3228`).
   - The **pointer overload does have a default**: `[[nodiscard]] bool InitializeFamily(mozilla::fontlist::Family* aFamily, bool aLoadCmaps = false);` (`gfxPlatformFontList.h:426-432`).
   - Semantics: on an uninitialized family it is passed into platform `GetFacesInitDataForFamily` (`gfxPlatformFontList.cpp:1986-1988`; declaration `gfxPlatformFontList.h:310-317`). On Windows, `aLoadCmaps=true` makes DirectWrite create an `IDWriteFontFace`, read the font's `cmap` table, and call `gfxFontUtils::ReadCMAP(...)` to fill `Face::InitData::mCharMap` (`gfxDWriteFontList.cpp:1494-1517,1529-1530`).
   - On an already initialized family, `aLoadCmaps=true` loops existing faces, and for any face with `mCharacterMap.IsNull()` creates a non-cached `gfxFontEntry` and synchronously calls `fe->ReadCMAP()` (`gfxPlatformFontList.cpp:1989-2010`).
   - Finally, if `aLoadCmaps && aFamily->IsInitialized()`, it calls `aFamily->SetupFamilyCharMap(list)` (`gfxPlatformFontList.cpp:2013-2015`), which aggregates face cmaps into the family cmap (`SharedFontList.cpp:638-705`). So `aLoadCmaps` controls eager per-face cmap loading **and** family cmap aggregation; it is not merely a hint.

7. **Same sync request or separate async operation?** Both exist, and must be distinguished:
   - Face initialization is part of the same **synchronous** `PContent::Msg_InitializeFamily` request. The IPDL comment says the message is sync because content cannot complete font matching until faces are populated (`PContent.ipdl:1538-1542`).
   - If `aLoadCmaps=true`, eager cmap loading is performed **inside that same sync parent handler**: either `gfxFontUtils::ReadCMAP` during face enumeration (`gfxDWriteFontList.cpp:1513`) or `gfxFontEntry::ReadCMAP()` on already-published faces (`gfxPlatformFontList.cpp:2005`).
   - Separate async paths also exist: child publishes a face cmap with `async SetCharacterMap` (`PContent.ipdl:1547-1565`; receiver `ContentParent.cpp:5741-5750`), asks for family aggregation with `async SetupFamilyCharMap` (`PContent.ipdl:1567-1573`; receiver `ContentParent.cpp:5760-5765`), and global eager loading uses `async StartCmapLoading` (`PContent.ipdl:1598-1613`; receiver `ContentParent.cpp:5768-5774`).

8. **Can the parent handler trigger `ReadCMAP`?** Yes, definitively:
   - Direct member call `fe->ReadCMAP()` at `gfxPlatformFontList.cpp:2005`, reachable from `RecvInitializeFamily` when the family is already initialized and `aLoadCmaps=true`.
   - A separate direct utility call `gfxFontUtils::ReadCMAP(...)` at `gfxDWriteFontList.cpp:1513`, reachable when face enumeration sees `aLoadCmaps=true`.
   - On Windows, `gfxFontEntry::ReadCMAP()` virtual implementation is `gfxDWriteFontEntry::ReadCMAP` at `gfxDWriteFontList.cpp:505-579`; it carries `AUTO_PROFILER_LABEL("gfxDWriteFontEntry::ReadCMAP", GRAPHICS)` at line 506 and emits `(fontlist-cmap)` / cmapdata logging at 569-576.

9. **Face enumeration every request or only particular cache states?** Only particular states:
   - The parent generation wrapper calls inner initialization only if `!family->IsInitialized() || aLoadCmaps` (`gfxPlatformFontList.cpp:3225-3227`).
   - Inner enumeration occurs only in `if (!aFamily->IsInitialized())` (`gfxPlatformFontList.cpp:1984-1988`).
   - If the family is already initialized, `aLoadCmaps=true` does **not** enumerate faces; it iterates the already-published `Face` records and loads missing cmaps (`gfxPlatformFontList.cpp:1995-2008`).
   - `Family::AddFaces` also guards against duplicate publication with `if (mFaceCount > 0) return;` (`SharedFontList.cpp:208-213`).

10. **Can a request return immediately when family already initialized?** Yes:
    - If `family->IsInitialized()` and `aLoadCmaps == false`, the generation wrapper's condition is false and it never calls the inner initializer (`gfxPlatformFontList.cpp:3225-3227`); the handler returns `IPC_OK()` immediately after validation.
    - If `aLoadCmaps == true`, the wrapper still calls inner initialization even for an initialized family. The inner loop skips faces whose cmaps are already non-null (`gfxPlatformFontList.cpp:1999`) and `SetupFamilyCharMap` returns early if `mCharacterMap` is non-null (`SharedFontList.cpp:641-643`), so it can be effectively a fast no-op, but it is not the same immediate return path.

## Exact call graph (REV)

```text
Content process font lookup
  gfxFontGroup::AddFamilyToFontList(fontlist::Family*, ...)
    gfx/thebes/gfxTextRun.cpp:2117-2132
    -> if (!aFamily->IsInitialized()) pfl->InitializeFamily(aFamily)
       gfx/thebes/gfxTextRun.cpp:2120
       (pointer overload default aLoadCmaps=false:
        gfx/thebes/gfxPlatformFontList.h:431-432)

  gfxFontGroup::FindFallbackFaceForChar(fontlist::Family*, ...)
    gfx/thebes/gfxTextRun.cpp:3174-3196
    -> if async fallback enabled and family not fully initialized:
       StartCmapLoadingFromFamily(...)
       gfx/thebes/gfxTextRun.cpp:3182-3186
       pref defined at modules/libpref/init/StaticPrefList.yaml:8228-8231
    -> else family.SearchAllFontsForChar(list, &data)
       gfx/thebes/gfxTextRun.cpp:3189-3190

  fontlist::Family::SearchAllFontsForChar(FontList*, GlobalFontMatch*)
    gfx/thebes/SharedFontList.cpp:507-584
    -> if no family charmap:
       gfxPlatformFontList::InitializeFamily(this, true)
       gfx/thebes/SharedFontList.cpp:509-521
       (explicit aLoadCmaps=true)

  gfxPlatformFontList::InitializeFamily(fontlist::Family*, bool aLoadCmaps)
    gfx/thebes/gfxPlatformFontList.cpp:1962-2018
    -> computes index = aFamily - families
       gfx/thebes/gfxPlatformFontList.cpp:1966-1973
    -> if off main thread and not font-init thread:
       NS_DispatchToMainThread(new InitializeFamilyRunnable(index, aLoadCmaps))
       gfx/thebes/gfxPlatformFontList.cpp:1974-1977
       (runnable at 1930-1960, with its own index/state checks at 1943-1952)
    -> if !XRE_IsParentProcess():
       ContentChild::SendInitializeFamily(GetGeneration(), index, aLoadCmaps)
       gfx/thebes/gfxPlatformFontList.cpp:1978-1982

IPDL
  PContent.ipdl:1520-1545
  sync InitializeFamily(uint32_t aGeneration, uint32_t aFamilyIndex,
                        bool aLoadCmaps)
    -> generated message PContent::Msg_InitializeFamily
       naming: ipc/ipdl/ipdl/lower.py:211-218,1086-1087
       receive case/invoke: ipc/ipdl/ipdl/lower.py:4774-4795,5263-5278
    -> generic IPC dispatch:
       ipc/glue/MessageChannel.cpp:1685-1724,1753-1778

Browser parent
  ContentParent::RecvInitializeFamily(aGeneration, aFamilyIndex, aLoadCmaps)
    dom/ipc/ContentParent.cpp:5732-5739
    declaration: dom/ipc/ContentParent.h:1182-1184
    -> auto* fontList = gfxPlatformFontList::PlatformFontList()
    -> MOZ_RELEASE_ASSERT(fontList)
    -> fontList->InitializeFamily(aGeneration, aFamilyIndex, aLoadCmaps)
    -> return IPC_OK()

  gfxPlatformFontList::InitializeFamily(uint32_t, uint32_t, bool)
    gfx/thebes/gfxPlatformFontList.cpp:3207-3228
    -> SharedFontList(), null check                         3210-3214
    -> generation check GetGeneration() != aGeneration      3215-3217
    -> shutdown check                                       3218-3220
    -> aFamilyIndex >= list->NumFamilies() check            3221-3223
    -> family = list->Families() + aFamilyIndex             3224
    -> if (!family->IsInitialized() || aLoadCmaps)          3225-3227
         InitializeFamily(family, aLoadCmaps)

  gfxPlatformFontList::InitializeFamily(fontlist::Family*, bool)
    gfx/thebes/gfxPlatformFontList.cpp:1962-2018
    -> uninitialized branch:
       GetFacesInitDataForFamily(aFamily, faceList, aLoadCmaps)   1986-1987
       aFamily->AddFaces(list, faceList)                          1988
    -> initialized + aLoadCmaps branch:
       for each existing face with null mCharacterMap:           1995-1999
         RefPtr<gfxFontEntry> fe = CreateFontEntry(face, aFamily) 2003
         fe->ReadCMAP()                                           2005
    -> if (aLoadCmaps && aFamily->IsInitialized()):
       aFamily->SetupFamilyCharMap(list)                          2013-2015

Windows face enumeration / cmap creation
  gfxDWriteFontList::GetFacesInitDataForFamily(...)
    gfx/thebes/gfxDWriteFontList.cpp:1456-1539
    -> collection->GetFontFamily(aFamily->Index())                1468-1469
    -> for each IDWriteFont (skip simulations / special cases)    1470-1485
    -> if PS name lookup failed OR aLoadCmaps:
       CreateFontFace + TryGetFontTable('cmap')                   1494-1507
       gfxFontUtils::ReadCMAP(...)                                1511-1515
    -> aFaces.AppendElement(Face::InitData{..., charmap})         1529-1530

Windows lazy/eager font-entry cmap read
  gfxDWriteFontEntry::ReadCMAP(FontInfoData*)
    gfx/thebes/gfxDWriteFontList.cpp:505-579
    -> AUTO_PROFILER_LABEL("gfxDWriteFontEntry::ReadCMAP", GRAPHICS) 506
    -> AutoTable cmapTable(this, 'cmap')                         521-529
    -> gfxFontUtils::ReadCMAP(cmapData, cmapLen, *charmap, ...)  529
    -> mShmemFace->SetCharacterMap(...) / TrySetShmemCharacterMap 546-552
    -> LOG_FONTLIST(("(fontlist-cmap) ..."))                     569-571
    -> LOG_CMAPDATA_ENABLED() -> charmap->Dump(...)              572-576

Face-record publication
  fontlist::Family::AddFaces(FontList*, nsTArray<Face::InitData>)
    gfx/thebes/SharedFontList.cpp:208-294
    -> duplicate guard mFaceCount > 0                           210-213
    -> simple-family slot selection                             215-255
    -> Alloc() face pointers and Face records                   257-274
    -> face->SetCharacterMap(...) when InitData has charmap     270-272
    -> publish mFaces = p; mFaceCount.store(count)              276-278
    -> optional LOG_FONTLIST "(shared-fontlist) ... added face" 280-293

Family character-map aggregation
  fontlist::Family::SetupFamilyCharMap(FontList*)
    gfx/thebes/SharedFontList.cpp:638-705
    -> if !XRE_IsParentProcess(): send async SetupFamilyCharMap  644-664
       parent receiver: ContentParent.cpp:5760-5765
       gfxPlatformFontList::SetupFamilyCharMap: gfxPlatformFontList.cpp:3273-3301
    -> parent: union face SharedBitSets                          666-694
    -> store family mCharacterMap                                695-704

Separate async face-cmap publication
  ContentChild SendSetCharacterMap
    -> PContent.ipdl:1547-1565 (async SetCharacterMap)
    -> ContentParent::RecvSetCharacterMap
       dom/ipc/ContentParent.cpp:5741-5750
    -> gfxPlatformFontList::SetCharacterMap
       gfx/thebes/gfxPlatformFontList.cpp:3230-3271
    -> face->mCharacterMap = GetShmemCharMap(&aMap)              3267-3270

Separate async global/all-family cmap loading
  PContent.ipdl:1598-1613 (async StartCmapLoading)
  ContentParent::RecvStartCmapLoading
    dom/ipc/ContentParent.cpp:5768-5774
  gfxPlatformFontList::StartCmapLoading
    gfx/thebes/gfxPlatformFontList.cpp:1666-...
  LoadCmapsRunnable::Run
    gfx/thebes/gfxPlatformFontList.cpp:1605-1650
    -> skips family.IsFullyInitialized()                       1625-1627
    -> InitializeFamily(&family, true)                         1629-1630
    -> eventually NotifyUpdatedFonts(false)                    1644-1648
```

## Keeping the five concepts separate

| Stage | What it means | Exact code |
|---|---|---|
| Family initialization | Family record gets its Face list populated and becomes `IsInitialized()` (`!mFaces.IsNull()`). | `SharedFontList.h:309-319`; `gfxPlatformFontList.cpp:1984-1988`; `SharedFontList.cpp:208-294`. |
| Font-face enumeration | Platform font API is asked for all faces in the family and `Face::InitData` is produced. | `gfxDWriteFontList.cpp:1456-1539`. Occurs only in the uninitialized branch. |
| Face-record publication | `InitData` is turned into shmem `Face` records and `mFaces`/`mFaceCount` are published. | `SharedFontList.cpp:257-278`. Separately, child-to-parent cmap publication uses `SetCharacterMap` (`gfxPlatformFontList.cpp:3230-3271`). |
| Character-map loading | Reading a face's `cmap` table into a `gfxCharacterMap`/`SharedBitSet`. | Eager during enumeration: `gfxDWriteFontList.cpp:1507-1515`. Eager on existing faces: `gfxPlatformFontList.cpp:1995-2006` → `gfxDWriteFontList.cpp:505-579`. Lazy: `gfxFontEntry::TestCharacterMap` → `ReadCMAP` at `gfxFontEntry.cpp:182-193`. |
| Character-map aggregation | Union of face cmaps stored as the family cmap for fast fallback rejection. | `SharedFontList.cpp:638-705`; triggered from `gfxPlatformFontList.cpp:2013-2015` when `aLoadCmaps=true`. |

## Existing logging and profiler coverage at REV

### Exact modules and macros found in source

- `gfxPlatform.cpp:2139-2164` defines exact `LazyLogModule` names:
  - `"fontlist"` at line 2141
  - `"fontinit"` at line 2142
  - `"textrun"` at line 2143
  - `"textrunui"` at line 2144
  - `"cmapdata"` at line 2145
  - `"textperf"` at line 2146
  - `"fontquery"` at line 2147
- `gfxPlatformFontList.cpp:58-70` defines `LOG_FONTLIST`, `LOG_FONTQUERY`, and `LOG_FONTINIT` macros over `gfxPlatform::GetLog(eGfxLog_fontlist/fontquery/fontinit)`.
- `SharedFontList.cpp:15-18` defines `LOG_FONTLIST` / `LOG_FONTLIST_ENABLED` over the same `eGfxLog_fontlist`.
- `gfxDWriteFontList.cpp:46-57` defines `LOG_FONTLIST`, `LOG_FONTLIST_ENABLED`, `LOG_FONTINIT`, and `LOG_CMAPDATA_ENABLED`.
- Generic IPC uses exact `LazyLogModule sLogModule("ipc")` and `IPC_LOG` at `ipc/glue/MessageChannel.cpp:51-52`.

### Existing messages/markers relevant to this path

- Face publication logging: `(shared-fontlist) family (%s) added face (%s) index %u, weight ..., style ..., width ...` at `SharedFontList.cpp:280-293`.
- Family index/name logging: `(shared-fontlist) family %u (%s)` at `SharedFontList.cpp:1056`; alias family logging at `SharedFontList.cpp:1098-1110`.
- Local face search logging: `SharedFontList.cpp:1361-1392`.
- DWrite cmap logging: `(fontlist-cmap) name: %s, size: %zu hash: %8.8x%s\n` at `gfxDWriteFontList.cpp:569-571`; cmapdata dump at 572-576.
- DWrite `ReadCMAP` profiler label: `AUTO_PROFILER_LABEL("gfxDWriteFontEntry::ReadCMAP", GRAPHICS)` at `gfxDWriteFontList.cpp:506`.
- Font init thread registration: `AUTO_PROFILER_REGISTER_THREAD("InitFontList")` at `gfxPlatformFontList.cpp:279`.
- System fallback profiler label: `AUTO_PROFILER_LABEL_DYNAMIC_NSCSTRING("gfxFontFamily::FindFontForChar", LAYOUT, charAndName)` at `gfxFontEntry.cpp:1788-1794`.
- Generic IPC receive/send logging: seqno/xid at `MessageChannel.cpp:1066-1068` and `1704-1705`.
- Generic IPC profiler marker: `IPCFlowMarker` (`MessageChannel.cpp:943-979`) emits `"IPCDispatch"` with message name and `flow` at `MessageChannel.cpp:1070-1081`, but only when `profiler_feature_active(ProfilerFeature::Flows)`.

### What is missing for Phase C

- `ContentParent::RecvInitializeFamily` has **no** `MOZ_LOG`, profiler label, or marker in its body (`ContentParent.cpp:5732-5739`).
- Neither `InitializeFamily(uint32_t,uint32_t,bool)` nor `InitializeFamily(fontlist::Family*,bool)` logs request id, generation, family index, family name, `aLoadCmaps`, or cache-state transitions.
- Existing `(fontlist-cmap)` logging is per face/cmap and does not carry the IPC request id or the five timestamps requested for Phase C.
- Existing `IPCDispatch` flow markers can correlate generic IPC but do not include font-list generation, family index, family name, or `aLoadCmaps`.

Therefore existing logging is insufficient; a separate diagnostic build with minimal instrumentation is warranted. The plan is in `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/instrumentation/DIAGNOSTIC-PLAN.md`.

## Remaining source-level gaps / caveats

- No complete local Firefox 162 checkout was available. All conclusions rely on exact-REV files enumerated in the hash table below.
- `gfxFontGroup.cpp` at REV is unavailable in the archives and absent from the REV manifest copy; content-side entry into `SearchAllFontsForChar` is traced through `gfxTextRun.cpp` and `SharedFontList.cpp` instead.
- No generated `PContentParent.cpp` was present; the mapping from `InitializeFamily` to `PContent::Msg_InitializeFamily` and `RecvInitializeFamily` is inferred from exact REV IPDL compiler rules (`lower.py`) plus the exact generated-name convention already observed in the provided profiles and prior analysis artifacts.
- The receiver thread conclusion is source-supported by IPDL dispatch and absence of custom threading annotations, but there is no explicit `NS_IsMainThread()` assertion inside `RecvInitializeFamily` itself.

## SHA-256 table for every source file cited

All paths below are local exact-REV copies under `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/`, except where noted.

| Pinned tree path | Local exact-REV path | SHA-256 |
|---|---|---|
| `dom/ipc/ContentParent.cpp` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/dom/ipc/ContentParent.cpp` | `6198a5b0f3604559e27c0c258edad5cb286480ee9081cc137efe5a517ceb9813` |
| `dom/ipc/ContentParent.h` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/dom/ipc/ContentParent.h` | `baf462687e12cf5e160c0aa8dcd3ac3895407f997dfb6432b9ec43d523a92f23` |
| `dom/ipc/PContent.ipdl` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/dom/ipc/PContent.ipdl` | `b4e634646f21a62f4d31fff47fc815b2ee82acdfd69544a1fac2fd881e37359f` |
| `gfx/thebes/gfxPlatformFontList.cpp` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/gfxPlatformFontList.cpp` | `3c719c866fbe08637aee4a8f2a057b2cc84e01dabcc953ffbbc5964e5c7b6697` |
| `gfx/thebes/gfxPlatformFontList.h` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/gfxPlatformFontList.h` | `86dc0a8e4dc52b3739136bc588e23a66d8df3d830507eb076bc8550aed5108b9` |
| `gfx/thebes/SharedFontList.cpp` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/SharedFontList.cpp` | `58a13fc4f4a2472c295ccff8843f9b230fec2db92fea664f9b1c9cdfdc51158f` |
| `gfx/thebes/SharedFontList.h` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/SharedFontList.h` | `d84c998bb52240571b4051b1a671dbf143b04e9ea35114bec5106c9160b3989b` |
| `gfx/thebes/SharedFontList-impl.h` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/SharedFontList-impl.h` | `c4359e82b6e15550c3c4d72b51e0311a5e77bcd46ecbf14398921c74dab085d1` |
| `gfx/thebes/gfxDWriteFontList.cpp` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/gfxDWriteFontList.cpp` | `0997d445635d2f22a38eea86e29dd28abafdf739b942cd738f4ea04bc769e78c` |
| `gfx/thebes/gfxDWriteFonts.cpp` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/gfxDWriteFonts.cpp` | `f7d333ecea33fea0f8ba89a62f922ec7784e9686b95cb4fcd86f9da3c66d8cb4` |
| `gfx/thebes/gfxFontEntry.cpp` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/gfxFontEntry.cpp` | `c16121b9cd67d159c4883f8a45f95c3398499086f005ff7eec725671ccd3915e` |
| `gfx/thebes/gfxTextRun.cpp` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/gfxTextRun.cpp` | `69db6be76e05136d0a55afe4d7063112b3b44d5334aa8b44bffc11b519a37947` |
| `gfx/thebes/gfxPlatform.cpp` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/gfxPlatform.cpp` | `5a3b8261e2ee1d084d84902e866d3e94cb67ed2ba38efe40e667ba497370ffdd` |
| `gfx/thebes/gfxPlatform.h` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/gfxPlatform.h` | `d9ddf35daf7123adfef9415e8472b94ff9d036d6d460773f267e4c74490dc542` |
| `modules/libpref/init/StaticPrefList.yaml` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/modules/libpref/init/StaticPrefList.yaml` | `81f0367fc8f0259c58b3cd020a8dc886f6076b655d48ada5eee5250c780fa76e` |
| `ipc/glue/MessageChannel.cpp` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/ipc/glue/MessageChannel.cpp` | `ba6ab0ff1eac8128942bf47507a0c40985aa211c8481fd7542b908a95bc5464a` |
| `ipc/ipdl/ipdl/lower.py` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/ipc/ipdl/ipdl/lower.py` | `6e7ac372925e44ec267c8c09f0337b1ae61b142b3cebac08135dc35e620a10af` |
| `gfx/thebes/gfxFontUtils.cpp` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/gfxFontUtils.cpp` | `ad2c4e5acb9f3b0fe6ae1b83e9f5fae2f1f93bee1e8855e22d342884e1911eb5` |
| `gfx/thebes/gfxFont.h` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/gfxFont.h` | `30d5810710ec3aaa6ca7b33f3de044020bd6aebf5e2378dcaede6fa87a1ba7dc` |
| `gfx/thebes/gfxFont.cpp` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/gfxFont.cpp` | `8e7a8009e794f3729853c07257ce84020e5c5ebccd01c0c8e75c62ecb469b0b7` |
| `gfx/thebes/gfxFontEntry.h` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/gfxFontEntry.h` | `be63bdd6bd3ebcb11f5d1599bd4659ff60ccb18b9184c4a00c8c48ba7c761bec` |
| `gfx/thebes/gfxSparseBitSet.h` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/gfxSparseBitSet.h` | `9d91110570d76164a9313570645a28645da59e2abfa6d060ac5f8621806f62e0` |
| `dom/ipc/ContentChild.cpp` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/dom/ipc/ContentChild.cpp` | `945a1dd0ac9e27f80e0f5dc601cf31a0ba46fd43633e65f4e3a0fd3dd81821fd` |
| `dom/ipc/ContentProcess.cpp` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/dom/ipc/ContentProcess.cpp` | `9265033548829163025cacf1ccd33e3e459b4928103ee7d9ac1b4b335f28a099` |
| `ipc/glue/MessagePump.cpp` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/ipc/glue/MessagePump.cpp` | `721eab7f63fd4bd4a35f9f3960dc90cb40daff46c5d0138935915ce91c9a3730` |
| `ipc/chromium/src/base/message_loop.cc` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/ipc/chromium/src/base/message_loop.cc` | `2319e826a19a619ccdfc6d51e21d2d68fdd53e4206ade68e27c3ba00828880e8` |
| `gfx/thebes/gfxFcPlatformFontList.cpp` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/gfx/thebes/gfxFcPlatformFontList.cpp` | `5a03ddaf98e6e32a38ec0efa47f6ac1cb955e465575fdcca2a490054bb00363b` |
| `tools/profiler/public/ProfilerLabels.h` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/tools/profiler/public/ProfilerLabels.h` | `e893692e1a979bb4b44e4fd0f10a124c19136725519653f58e8a6b250ee24aa9` |
| `tools/profiler/public/ProfilerMarkerTypes.h` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/tools/profiler/public/ProfilerMarkerTypes.h` | `da6e170c2312812791f4e50bdc42b4a45b1f7219265ac24c11ad6b6885b26fb2` |
| `xpcom/base/Logging.h` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/xpcom/base/Logging.h` | `077b74a7dc21ae2099479161d1b3549d08c9e9ed5445396aa74c459d17c68c0d` |
| `mfbt/Atomics.h` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/mfbt/Atomics.h` | `1098f2e8de3b5a0cebace7e7882973e2334281366e955c0b3e2b16b47df87bce` |
| `xpcom/threads/nsThreadUtils.h` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/xpcom/threads/nsThreadUtils.h` | `7de675304b3675ce70ec18dc83825a3220d02269e25ea392e1cb7660ac97bff2` |
| `xpcom/threads/nsThread.h` | `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/xpcom/threads/nsThread.h` | `10c43d1f0d46736a51a02b231dab09ad08c458c5c5567195d6f72cd0bd0d74b1` |
| REV marker file (not source) | `S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/source/central/REV.txt` | `45d32cab9a9feeb06e8d2dbead0be63c6407a18fb194ab133c95a7d05c913c11` |
| REV manifest (not source) | `S:/apps/llm/agentwork/.tmp/fontipc-investigation-a/src-verify/manifest.txt` | `8c52d8bee0d4db652474f5c7886e52fe0e6a905a2f53b21628db13267e6ebc53` |

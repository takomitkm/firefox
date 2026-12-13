# Minimal diagnostic instrumentation plan — Path B font IPC, pinned REV `37cde210054934bf909a7b6bb83a4c3e51441d0f`

Scope: a **separate Firefox diagnostic build** at the pinned REV. This is a plan, not a patch applied to the archived evidence. The goal is to assign one stable `request_id` to each `PContent::Msg_InitializeFamily` transaction and record the requested fields with thread IDs, while keeping runtime overhead small.

## Source facts this plan relies on

- IPDL declaration: `dom/ipc/PContent.ipdl:1544-1545` — `sync InitializeFamily(uint32_t aGeneration, uint32_t aFamilyIndex, bool aLoadCmaps);` (no default at IPDL level).
- Parent receiver: `dom/ipc/ContentParent.cpp:5732-5739`; declaration `dom/ipc/ContentParent.h:1182-1184`.
- Parent generation wrapper: `gfxPlatformFontList.cpp:3207-3228` (generation/index/shutdown checks and `!IsInitialized() || aLoadCmaps` gate).
- Parent pointer overload: `gfxPlatformFontList.cpp:1962-2018` (face enumeration, eager `ReadCMAP`, aggregation).
- Existing log modules are exact source names defined at `gfxPlatform.cpp:2139-2164`: `"fontlist"`, `"fontinit"`, `"textrun"`, `"textrunui"`, `"cmapdata"`, `"textperf"`, `"fontquery"`. IPC uses `"ipc"` at `ipc/glue/MessageChannel.cpp:51-52`.
- Existing profiler label example: `gfxDWriteFontList.cpp:506` (`AUTO_PROFILER_LABEL("gfxDWriteFontEntry::ReadCMAP", GRAPHICS)`).
- `PROFILER_MARKER_TEXT` is already used in `ContentParent.cpp:874,899,2509`; dynamic labels use `AUTO_PROFILER_LABEL_DYNAMIC_LOSSY_NSSTRING` at `ContentParent.cpp:4839,4852`.
- Thread APIs in pinned headers: `uint32_t nsThread::ThreadId()` at `xpcom/threads/nsThread.h:203`; `NS_DispatchToMainThreadQueue` / `IdleRunnable` in `xpcom/threads/nsThreadUtils.h:155,450`.
- `mfbt/Atomics.h` is present at REV (SHA-256 in the source report) for an atomic request counter.

No new MOZ_LOG module name, pref, or environment variable is invented below. The plan reuses the source-defined `"fontlist"` module (or profiler markers) and uses only build-time instrumentation. If an additional module is desired, it must be introduced explicitly in the diagnostic build; it is not claimed to exist at REV.

## Required fields and where they come from

| Field | Source at REV | Notes |
|---|---|---|
| `request_id` | No REV field exists. Add a content-side atomic `uint64_t` counter, allocated immediately before `SendInitializeFamily` in `gfxPlatformFontList.cpp:1978-1980`. | Must be carried in the message for this diagnostic build only. IPDL will need a temporary extra message argument or an attached annotation; do not alter production IPDL without a separate patch set. |
| `font_list_generation` | `GetGeneration()` (`gfxPlatformFontList.h:686`), already sent as `aGeneration` at `gfxPlatformFontList.cpp:1979`. | Use the transmitted value; parent also rechecks at `gfxPlatformFontList.cpp:3215`. |
| `family_index` | Computed as `aFamily - families` at `gfxPlatformFontList.cpp:1970`, transmitted as `aFamilyIndex` at line 1979-1980. | Parent validates at `gfxPlatformFontList.cpp:3221-3224`. |
| `family_name` | `aFamily->DisplayName().AsString(list)` / `aFamily->Key().AsString(list)`; exact accessors at `SharedFontList.h:284-286`, examples in `gfxDWriteFontList.cpp:1482-1483,1521-1522`. | Emit key and/or display name; display name is enough for readability. |
| `aLoadCmaps` | IPDL parameter at `PContent.ipdl:1544-1545`; used at `gfxPlatformFontList.cpp:1987,1995,2013`. | Record the raw boolean, not an inferred value. |
| `parent_receive_timestamp` | Earliest point inside `ContentParent::RecvInitializeFamily` (`ContentParent.cpp:5732`), before `PlatformFontList()`. | This is "handler entry", not link-layer arrival. Link arrival is approximated by generic `"ipc"` logging (`MessageChannel.cpp:1066-1068`). |
| `receiver_entry_timestamp` | Same function, immediately before `fontList->InitializeFamily(...)` at `ContentParent.cpp:5737`. | Distinct from parent_receive to expose any pre-dispatch/pre-platform overhead. |
| `initialization_start_timestamp` | Entry to `gfxPlatformFontList::InitializeFamily(uint32_t,uint32_t,bool)` (`gfxPlatformFontList.cpp:3207`). | Record before `SharedFontList()`/`MOZ_ASSERT`. |
| `initialization_end_timestamp` | Immediately before each return from that function (`gfxPlatformFontList.cpp:3213,3217,3220,3223,3227-3228`). | Use a single RAII guard so all early returns are covered. |
| `reply_timestamp` | Immediately before `return IPC_OK()` in `ContentParent::RecvInitializeFamily` (`ContentParent.cpp:5738`). | Underlying IPDL reply is sent after handler returns (`ipc/glue/MessageChannel.cpp:1744-1749`); document that this is a pre-reply timestamp, not wire-send. |
| thread ID per event | `nsThread::ThreadId()` (`xpcom/threads/nsThread.h:203`) where an `nsThread` is available; otherwise use profiler marker thread ID inherently attached to the marker. | Profiler markers already carry the emitting thread; MOZ_LOG lines must include an explicit id. |

Timestamps: use `TimeStamp` (already used for deadlines in `gfxPlatformFontList.cpp:1589,1598-1602,1641`) and emit relative microseconds from a single process-local base, plus a process identifier. Avoid wall-clock formatting in the hot path.

## Minimal patch set (diagnostic build only)

### 1. Request ID plumbing

- In `gfx/thebes/gfxPlatformFontList.cpp`, near the existing `SendInitializeFamily` call at lines 1978-1980:
  - allocate `request_id` from an atomic counter;
  - pass it into the temporary diagnostic-only IPDL message payload.
- In `dom/ipc/PContent.ipdl`, temporarily add the diagnostic argument to `InitializeFamily` (or add a parallel diagnostic message) for this build. Do not change the production signature semantics: the existing three arguments remain, and the new argument is diagnostic-only.
- In `dom/ipc/ContentParent.cpp:5732-5739`, accept the new argument and thread it into `gfxPlatformFontList::InitializeFamily(uint32_t,uint32_t,bool,uint64_t requestId)` or a diagnostic context object.

If modifying IPDL is unacceptable for the build, fallback: correlate by `(generation, family_index, content PID)`; this is explicitly weaker because multiple requests for the same family are allowed by `gfxPlatformFontList.cpp:3225-3227`.

### 2. Parent handler entry/exit instrumentation

At `dom/ipc/ContentParent.cpp:5732-5739`:

- Emit `MOZ_LOG(gfxPlatform::GetLog(eGfxLog_fontlist), LogLevel::Debug, (...))` lines for:
  - `parent_receive` (request_id, generation, family_index, aLoadCmaps, thread_id);
  - `receiver_entry` (same fields, timestamp);
  - `reply` (request_id, thread_id, timestamp).
- Wrap `fontList->InitializeFamily(...)` with an RAII scope whose destructor emits the `reply` line even if future code adds an early return.

Reason for using `"fontlist"`: it is an exact REV module (`gfxPlatform.cpp:2141`) and is already used throughout the font path. No invented module name.

### 3. Parent initialization wrapper instrumentation

At `gfx/thebes/gfxPlatformFontList.cpp:3207-3228`:

- Add overload with `requestId` (or a small `FontInitDiagContext*`), keeping the original signature as a forwarding wrapper.
- Add a RAII guard that emits one "init-end" event with:
  - `request_id`, `font_list_generation`, `family_index`, `family_name`, `aLoadCmaps`, `thread_id`;
  - `initialization_start_timestamp`, `initialization_end_timestamp`;
  - `cache_state_before` and `cache_state_after`, encoded exactly from `Family::IsInitialized()` / `Family::IsFullyInitialized()` (`SharedFontList.h:309-319`);
  - `outcome` = `stale_generation`, `shutdown`, `index_out_of_range`, `already_initialized_fast_return`, `initialized_faces`, `eager_cmaps`, `aggregated_family_cmap`, or combinations.

This covers the early returns at lines 3213, 3217, 3220, 3223 and the main path at 3225-3227.

### 4. Inner initialization / cmap instrumentation

At `gfx/thebes/gfxPlatformFontList.cpp:1962-2018`:

- Emit a small event when entering the uninitialized-face branch (1984-1988) with `face_count_requested` after `GetFacesInitDataForFamily`.
- Emit when entering the already-initialized eager-cmap branch (1989-2010) with `existing_face_count` and `cmaps_loaded_this_request`.
- Emit when `SetupFamilyCharMap` is invoked (2013-2015).

At `gfx/thebes/gfxDWriteFontList.cpp:1456-1539`:

- Emit one event per family enumeration when `aLoadCmaps=true`, with `dw_face_count`, `faces_skipped`, `faces_with_cmap_from_table`.
- Do **not** add per-face name logging unless `"fontlist"` is already enabled; use `LOG_FONTLIST_ENABLED()` defined at `gfxDWriteFontList.cpp:48-49`.

At `gfx/thebes/gfxDWriteFontList.cpp:505-579`:

- Optional: add `request_id` / thread id to the existing `(fontlist-cmap)` line (569-571) via a thread-local diagnostic context set around the request, so no new per-face string work occurs when logging is off.

### 5. Profiler markers (lower volume alternative)

If MOZ_LOG volume is too high:

- Add a typed marker using the exact `PROFILER_MARKER_TEXT` pattern already present at `ContentParent.cpp:874,899,2509`, or a typed `BaseMarkerType` modeled on `IPCFlowMarker` at `ipc/glue/MessageChannel.cpp:943-979`.
- Emit six instant markers per request, all with the same `request_id`: `parent_receive`, `receiver_entry`, `initialization_start`, `initialization_end`, `reply`, and optional `read_cmap` from `gfxDWriteFontEntry::ReadCMAP` (`gfxDWriteFontList.cpp:506`).
- Profiler markers inherently include thread ID; no separate thread-id field is needed for marker mode.
- Keep the existing `AUTO_PROFILER_LABEL("gfxDWriteFontEntry::ReadCMAP", GRAPHICS)` in place; do not rename it.

### 6. Thread ID helper

Define one inline helper in the diagnostic patch, used by all MOZ_LOG events:

- Where an `nsThread` object is available, use `nsThread::ThreadId()` (`xpcom/threads/nsThread.h:203`).
- Otherwise use the profiler marker's thread ID in marker mode; for MOZ_LOG mode, use a platform thread-id helper already available in the build, or store a process/thread identity supplied by the marker infrastructure. Do **not** invent a pref or env var for this.

## Event schema (one line per event, both modes)

```text
req=<request_id> proc=<pid> tid=<thread_id> event=<event_name>
gen=<font_list_generation> famidx=<family_index> fam=<family_name>
loadcmaps=<0|1> ts_us=<relative_us>
cache_before=<uninitialized|faces_only|fully_initialized>
cache_after=<uninitialized|faces_only|fully_initialized>
outcome=<...>
```

Event names, fixed vocabulary:

- `send` (content, optional but useful)
- `parent_receive`
- `receiver_entry`
- `initialization_start`
- `initialization_end`
- `read_cmap` (optional, DWrite only)
- `publication` (optional, after `Family::AddFaces`)
- `aggregation` (optional, after `SetupFamilyCharMap`)
- `reply`

## Enabling the diagnostic build

- For MOZ_LOG mode, set the existing module directly: `MOZ_LOG=fontlist:5` (module name exact from `gfxPlatform.cpp:2141`; level chosen because existing macros use `LogLevel::Debug` at `gfxPlatformFontList.cpp:59`, `SharedFontList.cpp:16`, `gfxDWriteFontList.cpp:47`).
- For IPC correlation, optionally also enable the existing `ipc` module (`MessageChannel.cpp:51-52`) to see seqno/xid lines at `MessageChannel.cpp:1066-1068,1704-1705`.
- For profiler mode, enable the profiler externally as usual; no new pref is proposed. Note `IPCDispatch` flow markers only appear when `profiler_feature_active(ProfilerFeature::Flows)` (`MessageChannel.cpp:1070-1081`), which is an existing feature gate in source, not a new pref invented here.

## Validation checklist

1. Build at REV with diagnostic patch only; verify `ContentParent::RecvInitializeFamily` emits `parent_receive`, `receiver_entry`, and `reply` for every `PContent::Msg_InitializeFamily`.
2. Verify `request_id` values are unique per content-process transaction and identical across content and parent events.
3. Verify `font_list_generation` equals the transmitted `aGeneration` and that stale-generation requests produce `outcome=stale_generation` with no face enumeration.
4. Verify `family_index` equals `aFamily - Families()` (`gfxPlatformFontList.cpp:1970`) and stays within `NumFamilies()` (`SharedFontList-impl.h:171`).
5. Verify `aLoadCmaps=false` requests on already-initialized families produce `outcome=already_initialized_fast_return` and no `read_cmap`/`aggregation` events.
6. Verify `aLoadCmaps=true` requests on already-initialized families produce `read_cmap` events only for faces whose `mCharacterMap.IsNull()` (`gfxPlatformFontList.cpp:1999`) and an `aggregation` event when `aFamily->IsInitialized()` (`gfxPlatformFontList.cpp:2013`).
7. Confirm event thread IDs: parent events for this path should share the PContent main worker / GeckoMain thread; any `read_cmap` events triggered from idle cmap loading should show the distinct `IdleRunnable` context (`gfxPlatformFontList.cpp:1581-1650`).
8. Compare reply timestamps with content-side marker end to quantify parent-side service time versus content-side wait without attributing unrelated parent work.

## Explicit gaps not solved by this plan

- It does not add link-layer arrival timestamps; `parent_receive` is handler entry. Link arrival can only be approximated by existing `"ipc"` logging at `MessageChannel.cpp:1066-1068`.
- It does not modify IPDL-generated code beyond a diagnostic-only argument; if that argument cannot be added, correlation falls back to `(generation, family_index, PID)` and may merge repeated requests.
- It does not prove the browser PID/GeckoMain thread label from source alone; validation step 7 is needed to confirm the source inference in a real profile.

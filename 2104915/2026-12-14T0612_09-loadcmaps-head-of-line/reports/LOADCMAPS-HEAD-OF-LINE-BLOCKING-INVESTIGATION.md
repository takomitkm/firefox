# LOADCMAPS-HEAD-OF-LINE-BLOCKING-INVESTIGATION.md

Continuation of Bug 2104915 Path B. Read-only with respect to original evidence (hashes verified). No Bugzilla edits, no production Gecko patches, no optimization implemented or recommended.

Evidence baseline:

| File | SHA-256 |
|---|---|
| `profile-cold_live_1.json` (21134851 B) | `144ba5110418696dfcba63b614d9f7053725dfce6fba50a10e275b5961daadb3` |
| `live-init-chains.json` (7323 B) | `ec449b29961096974e80c7e9b3c428c03f864267c1c916b22ad4d4b6366a17ac` |
| prior `PATH-B-COLD-FONT-INITIALIZATION-ROOT-CAUSE.md` | `157e16adf9126aab8fd0ac6f79cc27ee724e5fa208691439fa75d80a247df7b0` |
| prior `PATH-B-DISPATCH-ROOT-CAUSE-REVIEW.md` | `521c559cd542963063e905a7a3c19caf80c73d5b9ba0fe5a5e7cb94572705da1` |

New workspace inventory (176 files incl. both prior workspaces and this GHA run): `evidence/prior-evidence-manifest.json`. Original r1 profile and `profile-cold_live_1.json` re-hash MATCH.

---

## A. Executive conclusion

**The evidence now strongly supports, and in timing fully demonstrates, head-of-line blocking by `LoadCmapsRunnable`.** It does **not** establish the exact family identity, so the same-family/different-family question is answered by mechanism plus inference, not by measured names.

What is proven:

1. The parent-side dispatch delay for TX3 is **197.125 ms** and for TX4 **64.029 ms**, measured from parent-local IPC markers (`T2` parent `transferEnd` → `T4` parent `endpoint`). The subsequent handler time is **0.032 ms** (TX3) and **0.004 ms** (TX4); for TX6 the split is 0.391 ms dispatch and **24.692 ms** handler.
2. In all 9 independent captures analyzed, **96.2 % of every measured dispatch delay (400/416 one-ms samples; 419.171 ms total) is inside `LoadCmapsRunnable::Run()`** — and every individual delay ≥ 1 ms is 100 % accounted for by that runnable's samples (TX3: 196/196; TX4: 61/64; local runs: 45/45, 36/37, 58/58). `analysis/cross-capture-blocking-summary.md`.
3. Source at pinned REV `37cde210054934bf909a7b6bb83a4c3e51441d0f` shows the runnable is a parent-only `IdleRunnable` that performs exactly one complete family's `InitializeFamily(&family, true)` per `Run()`, with no yield, no deadline check, no message peek, and reposts itself to the idle queue. Its DirectWrite work (`CreateFontFace`, font-table/cmap extraction) runs synchronously on GeckoMain. `analysis/loadcmaps-runnable-source-and-family.md`, `analysis/idle-task-dispatch-semantics.md`.
4. GeckoMain is run-to-completion: `MessageLoop::RunTask` disables nested tasks around `task->Run()` (`ipc/chromium/src/base/message_loop.cc:493–508`), so the incoming sync `PContent::Msg_InitializeFamily` `MessageTask` cannot dispatch until `Run()` returns. This is a scheduling/serialization effect, not IPC priority starvation.
5. The background loader is triggered by the same content process's own async `StartCmapLoading` (content clock 439.08 and 470.06 ms; `analysis/startcmaploading-markers.json`), so the page's fallback search creates the queue that its later sync requests wait in. The no-JS repro page sends **no** `StartCmapLoading` and shows **zero** `LoadCmapsRunnable` samples, and its delays are ≤ 4 ms.

What is not proven: which font family the runnable was initializing and which family each IPC requested. No marker or log in the archived capture carries family index/name/generation, `aLoadCmaps`, or face count (`D`).

---

## B. Corrected parent IPC timeline

Re-derived independently from raw marker rows twice (`scripts/p2_timeline.py` in the prior workspace, and `scripts/cross_blocking.py` here), plus a third fully independent re-decode in `analysis/validated-ipc-timeline.md` (scripts `p2_profile_structure.py`, `p2_ipc_rows.py`, `p3_tx_decode.py`, `p4_timeline_calc.py`, all prechecked and ruff-clean). Parent PID 8580, GeckoMain TID 8312; content PID 7960, TID 7928. Parent and content clocks differ by ~1090 ms (`meta.startTime` 1797174454615.1326 vs 1797174455705.6165 = 1090.4839 ms; QPC snapshots and same-event IPC pairs give 1090.2426–1090.2728 ms, with ~0.23 ms anchor skew); only parent-local markers are used for parent-side decomposition.

| TX | seqno | content interval (ms) | anchor T2 transferEnd | anchor T4 endpoint | anchor T8 reply endpoint | **T2→T4 dispatch delay** | **T4→T8 handler** |
|---:|---:|---|---:|---:|---:|---:|---:|
| 1 | −46 | 154.8063–161.5139 | 1245.1907 | 1251.5652 | 1251.6882 | 6.3745 | 0.1230 |
| 2 | −50 | 429.9028–430.2758 | 1520.2309 | 1520.3371 | 1520.4241 | 0.1062 | 0.0870 |
| 3 | −55 | 470.0783–667.4346 | 1560.3652 | 1757.4905 | 1757.5226 | **197.1253** | 0.0321 |
| 4 | −57 | 718.4784–782.6493 | 1808.7946 | 1872.8233 | 1872.8277 | **64.0287** | 0.0044 |
| 5 | −58 | 782.6621–782.8723 | 1872.9877 | 1873.0087 | 1873.0392 | 0.0210 | 0.0305 |
| 6 | −59 | 782.8742–808.1012 | 1873.1802 | 1873.5709 | 1898.2626 | 0.3907 | **24.6917** |

The provisional values in the mission are confirmed to the digit.

Marker source semantics (`ipc/glue/MessageChannel.cpp`, pinned REV):

- `IPCMarker` fields (`:2314–2369`): `otherPid`, `messageSeqno`, `messageType`, `mSide`, `aDirection`, `MessagePhase::Endpoint`, `aMessage.is_sync()`; `transferStart`/`transferEnd` rows are transport-phase markers with `phase` and a `threadId` (I/O thread). The `endpoint` receiving row is emitted by `AddProfilerMarker(*aMsg, eReceiving)` inside `DispatchMessage` (`:1706`), *before* `DispatchSyncMessage`/`OnMessageReceived`. **It is a dispatch-time proxy, not a `RecvInitializeFamily` entry marker.** It is used here only as an upper bound for handler start and a lower bound for queueing; no exact handler-entry claim is made.
- Incoming message path: `OnMessageReceivedFromLink` (`:992–1129`) → `MessageTask` into `mPending` (`:1112`) → `task->Post()` (`:1128`) → `mWorkerThread->Dispatch` (`:1653–1662`) → `MessageTask::Run` → `RunMessage`/`DispatchMessage` (`:1685–1751`) → `DispatchSyncMessage` → `OnMessageReceived` (`:1753–1771`) → reply only after handler returns (`:1729–1750`).
- Reply `endpoint` is emitted at `:1747`; `transferStart/End` follow on the link.

Cross-check: reconstructing T2→T4 independently from raw rows gives the same values, and content-side `Send` markers (transferStart/End) bracket the same messages; the measured wire times are ≤ 0.1 ms, so the parent-side wait dominates. Because the endpoint marker precedes the handler by only a function call, the true handler service time can be slightly smaller than T4→T8 but cannot be larger; the queue delay can be slightly smaller than T2→T4 by that same negligible amount.

---

## C. Source-verified `LoadCmapsRunnable` call graph (pinned REV)

File digests and full line-by-line trace: `analysis/loadcmaps-runnable-source-and-family.md`. Verified key lines (re-checked directly): `gfxPlatformFontList.cpp:1581` class, `:1605` `Run`, `:1624` cursor advance, `:1625` skip if `IsFullyInitialized()`, `:1630` `InitializeFamily(&family, true)`, `:1635` single `break`, `:1642` idle repost, `:1666` `StartCmapLoading`, `:1668` parent-only assert.

Scheduler and ownership:
- `LoadCmapsRunnable` is a file-local `final : IdleRunnable` (`gfxPlatformFontList.cpp:1581–1660`), forward-declared `gfxPlatformFontList.h:180`, owned by `mLoadCmapsRunnable` (`gfxPlatformFontList.h:1127`).
- Only `gfxPlatformFontList::StartCmapLoading` (`:1666–1684`) creates it; `StartCmapLoadingFromFamily` (`:1558–1579`) is the request front end. Both guarantee **parent process** (assert `:1668`; child sends `async StartCmapLoading`, `PContent.ipdl:1613`, received by `ContentParent::RecvStartCmapLoading`, `ContentParent.cpp:5768–5774`).
- Execution thread: **parent GeckoMain**. Dispatch uses `NS_DispatchToMainThreadQueue(..., EventQueuePriority::Idle)` (`:1682–1683`, repost `:1642`). `InitializeFamily` on the parent requires main thread or the dedicated init thread (`:1974–1977`); here it is already main.

Per-family operation and selection:
- Cursor `mIndex` initialised from `aStartIndex`, advanced once per examined family (`:1624`). Skip criterion `family.IsFullyInitialized()` (`:1625–1628`; `SharedFontList.h:317–319` = faces present **and** family charmap present).
- First non-fully-initialized family gets `InitializeFamily(&family, true)` (`:1630`) and the loop `break`s (`:1635`): **exactly one family operation per `Run()`**, though that operation may touch every face of the family.
- Inner operation: `GetFacesInitDataForFamily` + `Family::AddFaces` for uninitialized families (`:1984–1988`), or — when faces already exist but cmaps are missing — loop `CreateFontEntry(...)->ReadCMAP()` for each face with a null `mCharacterMap` (`:1995–2010`), then `SetupFamilyCharMap` (`:2013–2015`).
- On Windows, `gfxDWriteFontList::GetFacesInitDataForFamily` (`gfxDWriteFontList.cpp:1456–1539`) per face does `IDWriteFont->CreateFontFace` (`:1497`), `TryGetFontTable(kCMAP)` (`:1508–1510`), `gfxFontUtils::ReadCMAP` (`:1513`). `gfxDWriteFontEntry::ReadCMAP` is labeled `AUTO_PROFILER_LABEL("gfxDWriteFontEntry::ReadCMAP", GRAPHICS)` (`:505–506`).

Reposting and control:
- If more families remain, it resets `mDeadline` and re-dispatches itself to `EventQueuePriority::Idle` (`:1640–1642`); on completion it cancels the task, runs `InitializeCodepointsWithNoFonts()`, and notifies children via `NotifyUpdatedFonts(false)` (`:1643–1648`).
- **Deadline is unused**: `SetDeadline` only stores (`:1589`); TODO `:1631–1634` (bug 1936489) says using it is a performance regression; reset at `:1641`. No internal time slicing.
- **No pending-message check, no yield, no nested loop** anywhere in `Run()` or in `InitializeFamily`: unlike `MessageChannel::Send()` (`MessageChannel.cpp:1324–1340`, `:1145–1211`), this path never spins the event loop.
- Cancellation is only `mLoadCmapsRunnable = nullptr` (`:1662–1664`); it is an `IdleRunnable`, not `CancelableIdleRunnable`, so an already-queued instance can still run; the `mGeneration` guard (`:1615–1617`) makes stale runs harmless. Rebuild resets the sentinel (`:759–760`).

Trigger path (why it runs at all):
- Content-side fallback under `gfx.font_rendering.fallback.async` (`StaticPrefs::gfx_font_rendering_fallback_async()`): global fallback loop (`gfxPlatformFontList.cpp:1486–1491`) and `gfxFontGroup::FindFallbackFaceForChar` (`gfxTextRun.cpp:3182–3187`) call `StartCmapLoadingFromFamily(i)` and defer the family. The asynchronous purpose comment is explicit at `:1991–1994` (“content-process file access overhead … crippling for DirectWrite on Windows”).
- If the pref is off or the family is otherwise searched synchronously, `Family::SearchAllFontsForChar` (`SharedFontList.cpp:507–521`) calls `InitializeFamily(this, true)`, which in a child becomes the **sync** `PContent::Msg_InitializeFamily` (`gfxPlatformFontList.cpp:1978–1981`).

---

## D. Runtime family identity

**No family identity exists in any archived profile.** Exhaustive search (`analysis/runtime-family-identity.json`, `analysis/p1-runtime-family-identity.log`):

- The only font-related markers are **12 `PContent::Msg_InitializeFamily` stack markers** (content PID 7960) with payload `{"type":"StackMarker"}` — no index, name, generation, `aLoadCmaps`, face count, or cache state.
- 168 string-table “font name” hits are **CSS fallback-list preference values** (e.g. `Times New Roman, MingLiU...`, `Microsoft YaHei, SimHei...`), not `fontlist::Family` runtime records. They must not be used to infer the family.
- No `shared-fontlist` / `fontlist-cmap` / `cmapdata` MOZ_LOG output is present (MOZ_LOG was not enabled in the capture); `meta.configuration` has no font logging.
- Native `gfxDWriteFontEntry::ReadCMAP` label identifies only the operation.
- The `StartCmapLoading` markers carry only seqno/messageType/direction.

Therefore the match table below cannot be completed from runtime data; instrumentation is required (`instrumentation/LOADCMAPS-DIAGNOSTIC-PLAN.md`, and §J).

---

## E. Same-family versus different-family analysis

| Transaction | Requested family | Background family | Same? | Handler work (T4→T8) | `aLoadCmaps` at sender | Inference |
|---|---|---|---|---|---|---|
| TX3 | unknown (index/name not in markers) | unknown | **unknown** | 0.032 ms ≈ none | **false** (`WhichPrefFontSupportsChar` → pointer overload default) | **Scenario A (same family) by elimination** |
| TX4 | unknown | unknown | **unknown** | 0.004 ms ≈ none | **true** (`SearchAllFontsForChar`) | **Scenario A (same family) by elimination** |
| TX6 | unknown | unknown | **unknown** | 24.692 ms (24/24 `CreateFontFace`) | **true** | **Handler did the work itself** — loader had not done this family (Scenario B-like, or loader lagging) |

Reasoning that supports A for TX3/TX4 without identity:

- Parent gate is `if (!family->IsInitialized() || aLoadCmaps) InitializeFamily(family, aLoadCmaps)` (`gfxPlatformFontList.cpp:3225–3228`). With `aLoadCmaps=false` (TX3), a 0.032 ms handler means `family->IsInitialized()` was already true at T4.
- At send time the child only calls `InitializeFamily` when the family was **not** initialized (`AddFamilyToFontList`: `if (!aFamily->IsInitialized()) …`; `WhichPrefFontSupportsChar`: same check; `SearchAllFontsForChar`: charmap null). So the family transitioned uninitialized→initialized between send and dispatch.
- The only actor that can initialize families in the parent during that interval is `LoadCmapsRunnable` (the sync handler had not run; samples in T2→T4 are 196/196 loader). Hence for TX3 the loader must have initialized the very family TX3 requested: **same-family overlap**.
- With `aLoadCmaps=true` (TX4), the inner function always runs, but 0.004 ms means every face's cmap and the family charmap were already present (`:1995–2010`, `:2013–2015`) — again only possible if the loader had already fully initialized that family: **same-family overlap**.
- TX6 (24.692 ms of `CreateFontFace` inside the handler) proves the loader had **not** yet initialized TX6's family at dispatch; the handler did it. This is different-family/not-yet-reached head-of-line blocking at the time of dispatch, even though a later loader pass would skip it.

This inference is mechanism-strong but still not identity-measured: a family could in principle have been initialized by an earlier sync handler for a different content process before TX3 arrived. The cross-process marker search shows all `InitializeFamily` messages in this profile have `otherPid = 7960`, i.e. only this content process, which weakens that alternative but does not eliminate initialization from async `SetCharacterMap`/`SetupFamilyCharMap` paths. State as high-confidence inference, not proof.

---

## F. Event-loop and priority explanation

Four concepts kept separate (`analysis/idle-task-dispatch-semantics.md`):

1. **Scheduling priority:** `LoadCmapsRunnable` is placed on the main thread's **idle** queue at creation and on every repost (`:1682–1683`, `:1642`). This only decides when the queued runnable is picked; the recorded deadline is unused.
2. **Preemption:** none on GeckoMain. `MessageLoop::RunTask` sets `nestable_tasks_allowed_ = false` around `task->Run()` (`message_loop.cc:493–508`); `DoWork` is gated on it (`:566–570`). `Run()` contains no nested loop. So an incoming sync IPC cannot be serviced mid-runnable.
3. **Dispatch priority of queued IPC tasks:** `MessageTask::GetPriority` maps `IPC::Message::priority()` (`MessageChannel.cpp:1518–1536`, `:1544`, `:1664–1668`). It orders *waiting* tasks only; `PContent::Msg_InitializeFamily` has no `[Priority=…]` annotation (`PContent.ipdl:1544–1545`), so no priority can jump it over a running task.
4. **Sync-IPC nested dispatch:** only exists while a thread is blocked inside `MessageChannel::Send()` (`:1324–1340`, `:1145–1211`) — not active while an idle runnable is executing. (This is the mechanism that lets a blocked child process handle nested messages; it does not help the parent.)

Consequence: with GeckoMain inside one DirectWrite-bound family operation, the sync `Msg_InitializeFamily` `MessageTask` sits in the main-thread queue. It runs at the first event-loop turn after `Run()` returns. The measured T2→T4 values are exactly that wait: TX3 197.125 ms, TX4 64.029 ms, both terminating at loader run boundaries (font samples continue immediately after each dispatch point in the 10 ms activity bins, `analysis/p2-deep-stacks.log`/prior `p2-deep-stacks` data).

The 9-capture occupancy result (§A.2) is the empirical confirmation: every delay ≥ 1 ms is fully covered by `LoadCmapsRunnable::Run()` samples, so it is not priority starvation, GC, or JS.

---

## G. DirectWrite wait attribution

Quantified in `analysis/directwrite-blocking-attribution.md` / `analysis/directwrite-stage-quant.json`:

| Window | Samples | Stage composition | CPU | Leaf modules |
|---|---:|---|---:|---|
| TX3 T2→T4 (197.125 ms) | 196 | `CreateFontFace` 166 (85 %), `CopyFontTable/GetFontTableInternal` 27 (14 %) | 15.309 ms (7.8 % busy) | `dwrite.dll` 102, `ucrtbase.dll` 81, `VCRUNTIME140.dll` 8, `ntdll.dll` 5 |
| TX4 T2→T4 (64.029 ms) | 64 | `CreateFontFace` 50 (78 %), `CopyFontTable` 10 | 7.310 ms (11.4 %) | `dwrite.dll` 32, `ucrtbase.dll` 23, `VCRUNTIME140.dll` 7, `win32u.dll` 1, `ntdll.dll` 1 |
| TX6 T4→T8 (24.692 ms) | 24 | `CreateFontFace` 24 (100 %) | 2.606 ms (10.6 %) | `ucrtbase.dll` 12, `dwrite.dll` 11, `ntdll.dll` 1 |

- The wait is **inside DirectWrite**, dominated by `IDWriteFontFace` creation and font-table (`cmap`) retrieval; Gecko frames (`CreateFontFace`, `CopyFontTable`, `ReadCMAP`, `InitializeFamily`) are present but never the leaf.
- Low CPU per sample (≈0.07–0.10 ms per 1 ms sample in `dwrite.dll` leaves) indicates blocking/waiting, not parsing or arithmetic. `gfxFontUtils::ReadCMAP` parsing (xul.dll code) is not a leaf, so cmap byte parsing is not the dominant cost.
- Unresolved: whether the blocking is font-file disk reads, page faults/memory-mapping, or internal DirectWrite synchronization/cache initialization. The profiler cannot separate them; `wpr.exe` exists locally (`C:/Windows/System32/wpr.exe`; `wpa.exe`/`xperf.exe` not on PATH). A WPR plan (providers: Kernel-Process, Disk/Kernel-File, Kernel-Memory, DirectWrite if registered, plus context switches; correlate by parent PID/TID and the exact T2→T4 wall window; require per-event process/thread/time/op/duration) is in the attribution file. **The ETW trace was not recorded; disk I/O is not proven.**

---

## H. Old report corrections

Consolidated supersessions (all from re-derivation, not preference):

1. **“Zero font samples inside all IPCs”** — wrong. It compared content-clock intervals to parent-clock samples; with the ~1090 ms offset, the parent windows analyzed were ~1 s early. Correct parent-aligned windows contain 196/196 and 64/64 font samples inside TX3/TX4 dispatch waits.
2. **“Parent JS compilation explains TX3/TX4”** — wrong. Parent JS in that period is browser-chrome/extension startup (`Schemas.sys.mjs`, `Extension.sys.mjs`, `TelemetryEnvironment.sys.mjs`), and it occurs ~1090 ms before the real windows; the delays contain no JS frames.
3. **“All relevant GHA font IPCs came from `AddFamilyToFontList`”** — wrong. Re-derived per sample: 7/292 `AddFamilyToFontList` (TX1 6 + TX2 1), 285/292 `FindFontForChar`, 88/292 `SearchAllFontsForChar` (TX4 64 + TX6 24). 292 = 6+1+197+64+0+24. `analysis/callpath-and-sample-reconciliation.md`, independently reproduced as 7/197/88 in `analysis/p6-quick-reconcile.json`.
   - The old `live-init-chains.json` “292/292 OTHER” was a **single-example generalization**: its one `examples.OTHER` stack is TX1 stack 1188 (`AddFamilyToFontList`), while the 20 `sample_times` are only the first 20 of 292 (TX1 6, TX2 1, first 13 of TX3). Five distinct stacks exist (1188/1969/2145/2195); the two carrying 285 samples (2145, 2195) were never inspected. Same profile, same content process, no dataset mismatch.
4. **Newer report's own over-generalization** — TX3 was labeled `FindFontForChar → SearchAllFontsForChar`, `aLoadCmaps=true`. Correct: TX3 (197 samples, stack 2145) is `FindFontForChar` inlined `WhichPrefFontSupportsChar` (`gfxTextRun.cpp:3601`, `:4113`), whose `InitializeFamily` call is the **pointer overload with default `aLoadCmaps=false`** (`gfxTextRun.cpp:4117–4119`). TX4/TX6 (stack 2195) go `FindFontForChar` → `CommonFontFallback` (`gfxPlatformFontList.cpp:1396`) → `SearchAllFontsForChar` (`SharedFontList.cpp:509–521`) → `InitializeFamily(this, true)`.
5. **Old 244.920 ms CPU sum** — both that and the 238.7 variant were computed over unaligned windows. 238.696 ms is simply the sum without TX1. Corrected parent-local CPU: 28.438 ms dispatch + 2.606 ms handler = 31.044 ms total; the waits are mostly non-CPU DirectWrite blocking.
6. **`ReadCMAP` 358 vs 60** — not a contradiction of dataset: 358 unique parent samples contain `gfxDWriteFontEntry::ReadCMAP` (716 frame occurrences); “60” counted the samples where the first font-related frame was not `CreateFontFace`. All 358 are on parent GeckoMain, none in content stacks.
7. Minor: the prior dispatch report cited the single-`break` at `gfxPlatformFontList.cpp:1627`; verified exact line is **1635** (with `:1630` call, `:1642` repost). The conclusion is unchanged.

---

## I. Remaining uncertainty

1. **Family identity** (name/index/generation/face count/state) for both the loader and each IPC — absent from all archived profiles; requires instrumentation.
2. **Same-family proof**: §E is high-confidence inference (gate semantics + single-actor argument), not measured identity; async `SetCharacterMap`/`SetupFamilyCharMap` initialization could theoretically account for TX3/TX4 fast handlers.
3. **T3/T5/T6/T7**: no direct markers; T4 is a dispatch-time proxy (see §B), so handler entry/exit and font-operation boundaries are bounded, not measured.
4. **DirectWrite stall cause**: disk I/O vs page fault/mapping vs internal DirectWrite wait is unresolved; no ETW/WPR trace.
5. **TX5** (`aLoadCmaps` true/false, family) is unsampled: 0.210 ms interval is below the 1 ms sampling period; its `aLoadCmaps=true` is inferred from adjacent TX4/TX6 stacks.
6. **One OS-cold capture**: reproducibility across truly cold VMs is unmeasured; the mechanism reproduces in 8 other captures but magnitudes differ with cache warmth.
7. **`aLoadCmaps` values** come from symbolized call sites plus pinned source, not from an IPC payload field (no such payload in the profiler markers).

---

## J. Smallest next experiment

One diagnostic build at the pinned REV with **profiler markers only** (no disk logging in the hot path), per `instrumentation/LOADCMAPS-DIAGNOSTIC-PLAN.md`, covering:

- Background actor: `LoadCmapsRunnable` creation/schedule/enter/exit/repost/complete; per family `loadTaskRunId`, generation, index, `family.Key()/DisplayName()`, `IsInitialized()`, `IsFullyInitialized()`, `NumFaces()`; per-`ReadCMAP`/`CreateFontFace` operation counters attributed by thread-local `loadTaskRunId`.
- Sync actor: `OnMessageReceivedFromLink` (T2), `MessageTask::Run`/`DispatchMessage` (T3), `ContentParent::RecvInitializeFamily` entry/exit (T4/T7) with request id, generation, index, resolved family name, `aLoadCmaps`; `InitializeFamily(uint32,uint32,bool)` entry/exit (T5/T6) with before/after cache state and outcome; reply send (T8).
- Child: send/enter/reply-receive markers for T0/T1/T9/T10 with the same request id and a calibrated cross-process `TimeStamp` basis.
- Separate `request_id` and `loadTaskRunId` namespaces so the background task and IPC handler are never conflated; include PID/TID on every marker; baseline 3 runs to quantify marker overhead.

This single experiment resolves I.1, I.2, I.3, I.5 and I.7 simultaneously. No optimization is proposed here; whether the loader should time-slice or yield is explicitly out of scope until that data exists.

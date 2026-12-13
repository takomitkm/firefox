# PATH-B-DISPATCH-ROOT-CAUSE-REVIEW.md

Follow-up to `fontipc-path-b-investigation/reports/PATH-B-COLD-FONT-INITIALIZATION-ROOT-CAUSE.md`. Read-only with respect to all existing evidence; prior workspace inventory and SHA-256 manifest: `evidence/prior-evidence-inventory.json` (124 files). No Bugzilla edits, no Gecko production patches, no optimization proposal.

## Executive correction

**The earlier root-cause classification was wrong.** It attributed the 197 ms/64 ms content-side IPC waits to parent JS compilation because it compared parent sample timestamps and content IPC timestamps directly. Process `meta.startTime` proves the clocks are offset by ~1090 ms (content PID 7960 started after parent PID 8580). Using the parent's own IPC markers in one clock gives the real timeline:

- tx3: T2=1560.365, T4=1757.491 → **197.125 ms queue delay**; T4→T8 handler = 0.032 ms.
- tx4: T2=1808.795, T4=1872.823 → **64.029 ms queue delay**; handler = 0.004 ms.
- tx6: T2→T4=0.391 ms; handler=24.692 ms.

During the tx3/tx4 queue delay, parent GeckoMain was executing a **separate cold font task**: `LoadCmapsRunnable::Run()` → `gfxPlatformFontList::InitializeFamily(Family*, true)` → `gfxDWriteFontEntry::ReadCMAP` → `CopyFontTable` → `CreateFontFace` blocked in `dwrite.dll`. That idle runnable started at ~1529 parent ms (before tx3's T2 at 1560 ms) and ran until ~1867 parent ms, processing one family per run and re-posting itself. The 197 ms and 64 ms IPC waits were queued behind a single long DirectWrite/cmap operation; the sync handler itself was essentially instant when dispatched.

**Revised classification: parent main-thread queueing behind a cold `LoadCmapsRunnable` DirectWrite cmap task.** The 294 ms is genuine font-related work, but not the work requested by the waiting IPCs, and not JS.

## 1. Exact identity of parent JS workloads

See [parent-js-identity.md](../../analysis/parent-js-identity.md) and [p0-parent-js-identity.json](../../analysis/p0-parent-js-identity.json).

Parent JS is browser chrome/extension startup: `resource://gre/modules/Schemas.sys.mjs` (152 frame occurrences in the old misaligned tx3 window), `Extension.sys.mjs` (65), `ExtensionParent.sys.mjs`, `chrome://global/content/customElements.js`, `TelemetryEnvironment.sys.mjs`. No HTTP/page URL and no PostHog. `innerWindowID` for module frames is 0; the only non-zero parent window is chrome (`chrome://gfxsanity/...`). `funcTable`/`resourceTable` are absent, but `frameTable.location` strings and `ChromeUtils.importESModule` marker names give exact script identity. In the correct parent windows, the two long transactions contain **no JS frames at all**.

## 2. Corrected content-side call path

See [content-callpath-reconciliation.md](../../analysis/content-callpath-reconciliation.md) and [p1-content-callpath.json](../../analysis/p1-content-callpath.json).

- TX1/TX2: `gfxFontGroup::AddFamilyToFontList(fontlist::Family*, …)` from `InitScriptRun` during initial font-group construction → pointer overload `InitializeFamily(aFamily)` with **default `aLoadCmaps=false`**.
- TX3–TX6: `gfxFontGroup::FindFontForChar` → `Family::SearchAllFontsForChar` → `InitializeFamily(this, true)` → **explicit `aLoadCmaps=true`**. This is dynamic missing-glyph fallback, not initial CSS-family-list construction. TX4/TX6 stacks show `SearchAllFontsForChar` explicitly.

## 3. Exact `aLoadCmaps` value and semantics

Pointer overload defaults `false` (`gfxPlatformFontList.h:431–432` at pinned REV); IPDL and parent generation overload have no default. TX1/TX2 used `false`, TX3–TX6 used `true`. With `true`, the parent handler eagerly reads face cmaps (`ReadCMAP`) and aggregates family charmaps; confirmed source lines are in the prior `SOURCE-RECEIVER-AND-CMAPS.md`.

## 4. Parent IPC dispatch timeline

Measured; see [ipc-dispatch-timeline.md](../../analysis/ipc-dispatch-timeline.md) and [p2-dispatch-timeline.json](../../analysis/p2-dispatch-timeline.json). The table in §Executive correction is authoritative. T2/T4/T8 come from `IPCMarker` phases recorded by `MessageChannel::AddProfilerMarker`; seqnos correlate content and parent events. T3, T5–T7 require instrumentation.

## 5. Parent event-loop/dispatch mechanism

Source at pinned REV: `MessageChannel::OnMessageReceivedFromLink` (992–1113) inserts messages into `mPending` then `MessageTask::Post` dispatches a runnable to `mWorkerThread` (GeckoMain for PContent parent). `MessageTask::GetPriority` maps `mMessage->priority()` to a runnable priority; no source evidence that `PContent::Msg_InitializeFamily` receives priority above normal. `DispatchMessage` (1685) is invoked from the event-loop task; `DispatchSyncMessage` (1753) calls `OnMessageReceived` → `ContentParent::RecvInitializeFamily`. Therefore a sync IPC cannot be dispatched while GeckoMain is inside a synchronous non-nested task. The occupying `LoadCmapsRunnable::Run` is an `IdleRunnable` but once entered it blocks the same thread through one full `InitializeFamily(..., true)` call (one family per `Run`, `break` at `gfxPlatformFontList.cpp:1627`), re-posting itself at the end. The parent IPC receiving markers for our TX3/TX4 occur at 1757.491/1872.823, exactly at run boundaries, with LoadCmaps samples before/after; this confirms queue-until-run-boundary behavior.

Caveat: IPC markers on the parent GeckoMain track can include events from non-profiled threads (`AddProfilerMarker` uses `MarkerThreadId::MainThread()` for those). The `PContent::Msg_InitializeFamily` markers are seqno-correlated with the content process and have `sync=true`, so the endpoint markers used here are the dispatched message, not a flow duplicate. `IPCDispatch` flow markers were not requested by the capture features (`Flows` not in `MOZ_PROFILER_STARTUP_FEATURES`).

## 6. Reconciled CPU and ReadCMAP sample counts

See [numeric-reconciliation.md](../../analysis/numeric-reconciliation.md). Summary:

- CPU: 244.920 ms old sum; 238.696 ms = sum without TX1 (source of "238.7"). Both used unaligned clocks. Corrected aligned CPU: 28.438 ms dispatch + 2.606 ms handler = 31.044 ms; wall waits are mostly no-CPU time in `dwrite.dll`.
- ReadCMAP: **358 unique parent GeckoMain samples** contain `gfxDWriteFontEntry::ReadCMAP` (716 frame occurrences). "60" counted samples where it was not the leading font frame. No other thread/process contributed.

## 7. Revised root-cause classification

**Parent-side queueing behind a cold `LoadCmapsRunnable`/DirectWrite cmap-loading task.** Evidence: (a) T2→T4 is 197.125 ms and 64.029 ms; (b) T4→T8 is nearly zero for those transactions; (c) the parent samples in T2→T4 are 193/196 and 60/64 font/cmap samples rooted in `LoadCmapsRunnable::Run()`; (d) the task began before tx3's T2 and ended at the tx4 dispatch boundary; (e) tx6's 24.7 ms handler time is the one case where font work happened inside the receiver itself. This is neither "JS compilation" nor "no font work"; both earlier statements were artifacts of clock misalignment.

## 8. Remaining uncertainties

1. Exact family identity/index/generation for the blocking `LoadCmapsRunnable` family and for each IPC is still unavailable in production markers.
2. T3 and T5–T7 are not marked; T4 is a proxy from `DispatchMessage` marker semantics, not a direct `RecvInitializeFamily` marker.
3. The earliest parent receive timestamp (T2) is `transferEnd`, not the absolute first byte arrival; link-level `transferStart` markers exist but were not needed for the queue measurement.
4. No ETW/disk-I/O trace confirms whether the low-CPU DirectWrite wait is file I/O, memory mapping, or internal synchronization; only stack evidence is available.
5. Only one OS-cold GHA trial exists; no new captures were run in this follow-up, per instruction.

## 9. Smallest next experiment

An instrumented Firefox build at pinned REV with **profiler markers only** (no MOZ_LOG writes in the hot path):

- `MessageChannel:OnMessageReceivedFromLink` entry + `MessageTask::Post` (T2/T2.5),
- `MessageTask::Run`/`DispatchMessage` entry (T3),
- `ContentParent::RecvInitializeFamily` entry/exit (T4/T7) with request_id/generation/index/name/aLoadCmaps,
- `gfxPlatformFontList::InitializeFamily` entry/exit (T5/T6),
- reply send (T8),
- plus a cross-process `TimeStamp` basis exchange so T0/T1/T9/T10 can be compared in one clock.

This is fully specified in [ipc-dispatch-timeline.md](../../analysis/ipc-dispatch-timeline.md) §"Source-level timeline instrumentation plan" and extends [DIAGNOSTIC-PLAN.md](../../instrumentation/DIAGNOSTIC-PLAN.md). It would resolve family identity and handler service time without changing production behavior.

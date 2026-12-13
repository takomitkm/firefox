# IPC dispatch timeline — measured from existing GHA profile

The full T0–T10 timeline is **partially measurable** from the existing profile. Parent-side IPC markers (`ipc/glue/MessageChannel.cpp:2314–2369`, `IPCMarker` payload) record multiple phases per message in the parent's own clock; content-side `PContent::Msg_InitializeFamily` markers are in the content clock. Cross-process clocks are **not aligned** (content process `meta.startTime` is ~1090 ms after parent), but parent `transferEnd`/`endpoint`/reply timestamps are directly comparable to parent samples.

## Measured parent-side timeline (parent-local clock)

Data: `analysis/p2-dispatch-timeline.json`, produced by `scripts/p2_timeline.py`.

| TX | T2 parent transferEnd | T4 parent endpoint/dispatch | T8 parent reply | **T2→T4 queue** | **T4→T8 handler** |
|---:|---:|---:|---:|---:|---:|
| 1 | 1245.1907 | 1251.5652 | 1251.6882 | 6.375 ms | 0.123 ms |
| 2 | 1520.2309 | 1520.3371 | 1520.4241 | 0.106 ms | 0.087 ms |
| 3 | 1560.3652 | 1757.4905 | 1757.5226 | **197.125 ms** | 0.032 ms |
| 4 | 1808.7946 | 1872.8233 | 1872.8277 | **64.029 ms** | 0.004 ms |
| 5 | 1872.9877 | 1873.0087 | 1873.0392 | 0.021 ms | 0.031 ms |
| 6 | 1873.1802 | 1873.5709 | 1898.2626 | 0.391 ms | **24.692 ms** |

For tx6 the 24.692 ms T4→T8 handler time includes `gfxDWriteFontEntry::CreateFontFace`/`ReadCMAP` samples; this is genuine receiver service time, unlike tx3/tx4 where the handler itself was ~0 ms.

Each request is correlated by `-messageSeqno` (`-46, -50, -55, -57, -58, -59`) between content send markers and parent receive/reply markers.

## T0–T10 availability

| Event | Availability | Notes |
|---|---|---|
| T0 content enters InitializeFamily | content samples + marker stacks | process-local time |
| T1 content sends sync IPC | content `IPC` marker endpoint/transferStart/transferEnd | process-local time |
| T2 parent transport receives | **measured**: parent `IPC` `direction=receiving`, `phase=transferEnd` | closest available link-level receive |
| T3 parent actor begins dispatch | not directly marked; bounded by T2 and T4 | `MessageTask::Run`/`DispatchMessage` source path |
| T4 `RecvInitializeFamily` entry | **measured proxy**: parent `IPC` receiving `endpoint` | source: `DispatchMessage` emits `AddProfilerMarker(..., eReceiving)` immediately before `DispatchSyncMessage` → `OnMessageReceived` → handler |
| T5 font op begins / T6 completes | not marked in production build; 0–24.7 ms T4→T8 gives upper bound | see diagnostic plan |
| T7 handler exits | not directly marked | — |
| T8 parent sends reply | **measured**: parent `IPC` `direction=sending`, `messageType=PContent::Reply_InitializeFamily`, `phase=endpoint` | — |
| T9 content receives reply | content `IPC` receiving markers | process-local time |
| T10 content returns | content `PContent::Msg_InitializeFamily` end marker | process-local time |

## Important clock caveat

Per-process `meta.startTime`: parent 1797174454615.1326 ms, content 1797174455705.6165 ms (~1090.5 ms later). A content clock at 470 ms corresponds to roughly 1560 ms in the parent clock for the same wall instant. This is why direct comparison of parent samples to content transaction intervals in the prior report was invalid. For cross-process timestamps, use marker seqnos (done here) or instrument `TimeStamp` values passed in the message (see plan).

## Parent-side blocker during the queue delay

Parent samples in T2→T4 for tx3 (196 samples, 15.309 ms CPU) and tx4 (64 samples, 7.310 ms CPU) are almost entirely:

`nsAppShell::Run → mozilla::ipc::MessagePump::Run → NS_ProcessNextEvent → TaskController::DoExecuteNextTaskOnlyMainThreadInternal → LoadCmapsRunnable::Run → gfxPlatformFontList::InitializeFamily(Family*, true) → gfxDWriteFontEntry::ReadCMAP → CopyFontTable → CreateFontFace → dwrite.dll`

`LoadCmapsRunnable::Run()` is an `IdleRunnable` but initializes one family per run and re-posts itself to the idle queue (`gfxPlatformFontList.cpp:1581–1650`); once a family's `ReadCMAP` enters DirectWrite, the main thread does not return to the event loop until that synchronous call completes. Because IPC messages are posted to the worker thread's event loop (`MessageChannel.cpp:1113`, `MessageTask::Post` → `mWorkerThread->Dispatch`), the `InitializeFamily` sync requests waited for run-boundary dispatch.

## Source-level timeline instrumentation plan (diagnostic build)

The existing [DIAGNOSTIC-PLAN.md](../../instrumentation/DIAGNOSTIC-PLAN.md) should be extended with earliest-parent-receive markers:

1. In `MessageChannel::OnMessageReceivedFromLink` (`MessageChannel.cpp:992+`) add a low-overhead profiler marker carrying seqno, message type, `mSide`, `TimeStamp::Now()`, and thread ID at function entry (T2 link arrival) and after `mPending.insertBack(task)` (T2.5 queued).
2. At `MessageTask::Run` start / `MessageChannel::DispatchMessage` entry (`1685`) add a marker (T3).
3. At `ContentParent::RecvInitializeFamily` entry (`ContentParent.cpp:5732`) and exit (`5738`) add the existing plan's T4/T7 markers with stable request_id, generation, index, name, aLoadCmaps.
4. At `gfxPlatformFontList::InitializeFamily(uint32,uint32,bool)` and the pointer overload add T5/T6 markers.
5. At reply send in `DispatchMessage` (`1747`) and content receive in `Send` (`1411`) add T8/T9 markers carrying the same seqno.
6. Use `TimeStamp` with a process-pair calibration: include monotonic raw timestamp + process boot-relative offset in each marker, or use one IPC message to exchange `TimeStamp` bases; do not assume profile-local zero is shared.
7. Prefer profiler markers (preallocated) over MOZ_LOG writes in the hot path.

This diagnostic build was not produced; no Firefox source changes were made.

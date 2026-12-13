# Idle-task dispatch semantics at pinned REV `37cde210054934bf909a7b6bb83a4c3e51441d0f`

Scope: exact event-loop / IPC delivery semantics relevant to Firefox Bug 2104915, READ-ONLY from
the archived corpus at `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/`.
Line numbers are REV line numbers. No source was modified.

## File digests (SHA-256, archived corpus)

| File | SHA-256 |
|---|---|
| `gfx/thebes/gfxPlatformFontList.cpp` | `3c719c866fbe08637aee4a8f2a057b2cc84e01dabcc953ffbbc5964e5c7b6697` |
| `gfx/thebes/gfxPlatformFontList.h` | `86dc0a8e4dc52b3739136bc588e23a66d8df3d830507eb076bc8550aed5108b9` |
| `gfx/thebes/SharedFontList.h` | `d84c998bb52240571b4051b1a671dbf143b04e9ea35114bec5106c9160b3989b` |
| `gfx/thebes/gfxDWriteFontList.cpp` | `0997d445635d2f22a38eea86e29dd28abafdf739b942cd738f4ea04bc769e78c` |
| `ipc/glue/MessageChannel.cpp` | `ba6ab0ff1eac8128942bf47507a0c40985aa211c8481fd7542b908a95bc5464a` |
| `ipc/glue/MessageChannel.h` | `3b8bb1e4a0d057e17654fc4b71caca50be69175bd8bcaf888a42aba225cba5f4` |
| `ipc/glue/MessagePump.cpp` | `721eab7f63fd4bd4a35f9f3960dc90cb40daff46c5d0138935915ce91c9a3730` |
| `ipc/chromium/src/base/message_loop.cc` | `2319e826a19a619ccdfc6d51e21d2d68fdd53e4206ade68e27c3ba00828880e8` |
| `dom/ipc/ContentParent.cpp` | `6198a5b0f3604559e27c0c258edad5cb286480ee9081cc137efe5a517ceb9813` |
| `dom/ipc/PContent.ipdl` | `b4e634646f21a62f4d31fff47fc815b2ee82acdfd69544a1fac2fd881e37359f` |
| `xpcom/threads/nsThreadUtils.h` | `7de675304b3675ce70ec18dc83825a3220d02269e25ea392e1cb7660ac97bff2` |

## Four distinct concepts — do not conflate

1. **Scheduling priority of the runnable** — which queue the runnable is placed in and therefore
   *when it is picked up*. `LoadCmapsRunnable` is dispatched to
   `EventQueuePriority::Idle` (`gfxPlatformFontList.cpp:1642`, `:1682-1683`) via
   `NS_DispatchToMainThreadQueue` (declared `xpcom/threads/nsThreadUtils.h:155-156`). It inherits
   `IdleRunnable` → `DiscardableRunnable` + `nsIIdleRunnable` (`nsThreadUtils.h:450-461`). This is
   the only sense in which it is "idle-priority."
2. **Preemption** — whether an already-running task can be suspended mid-body by another task.
   On GeckoMain, **no**: tasks are run to completion by a single thread and the loop explicitly
   disables nesting while a task runs (`ipc/chromium/src/base/message_loop.cc:493-508`). No source
   path in `LoadCmapsRunnable::Run()` enters a nested loop.
3. **Dispatch priority of queued IPC tasks** — among tasks *waiting in a queue*, IPC messages
   carry an `IPC::Message::PriorityValue` mapped to `nsIRunnablePriority` by
   `MessageChannel::ToRunnablePriority` (`MessageChannel.cpp:1518-1536`, applied at `:1544`),
   and `MessageTask::GetPriority` returns it (`:1664-1668`). This affects ordering when the event
   loop selects the *next* task; it does not interrupt the current one.
4. **Sync IPC delivery / nested dispatch while blocked in `Send()`** — a *different* state from
   "a runnable is executing." While a process is blocked waiting for a sync reply,
   `MessageChannel::Send()` calls `ProcessPendingRequests()` on each wake
   (`MessageChannel.cpp:1324-1340`, `:1145-1211`) and may dispatch deferred nested messages
   (`ShouldDeferMessage`, `:905-940`). This is how the channel avoids deadlock on nested sync
   messages. It is **not** available to, and is not invoked by, `LoadCmapsRunnable::Run()`.

## What makes the runnable idle-priority

- `gfxPlatformFontList::StartCmapLoading` dispatches with
  `NS_DispatchToMainThreadQueue(do_AddRef(mLoadCmapsRunnable), EventQueuePriority::Idle)`
  (`gfxPlatformFontList.cpp:1682-1683`); each repost in `Run()` does the same (`:1640-1642`).
- `NS_DispatchToMainThreadQueue` is the XPCOM API for dispatching to "the specified queue of the
  main thread" (`xpcom/threads/nsThreadUtils.h:145-156`). The timeouts/deadline contract for idle
  queues is documented at `:158-183`: an idle runnable may receive `SetDeadline`/`SetTimer` and is
  expected to handle timeouts itself.
- The hybrid event loop includes an explicit idle path: `MessageLoop::PostIdleTask` pushes onto
  `deferred_non_nestable_work_queue_` (`message_loop.cc:419-426`);
  `ProcessNextDelayedNonNestableTask` pops from it only when `state_->run_depth <= run_depth_base_`
  (`:386-397`); `DoIdleWork()` calls it first (`:616-618`). In the Gecko main-thread pump,
  `MessagePump::Run()` processes one XPCOM event (`MessagePump.cpp:83`), then delayed work
  (`:91`), and only if neither did work does it call `aDelegate->DoIdleWork()` (`:99-102`), then
  finally sleeps/processes an event (`:105`). The comment at `:86-90` stresses that exactly one
  task is processed per `DoWorkRunnable` event so MessageLoop tasks and XPCOM events have equal
  priority.
- `LoadCmapsRunnable::SetDeadline()` merely stores the value (`gfxPlatformFontList.cpp:1589`);
  the TODO at `:1631-1634` explicitly declines to use it for further work (bug 1936489), and it is
  reset before each repost (`:1641`). So the idle deadline constrains *when the task may start /
  be promoted*, not how much work it does once started.

## Once `Run()` starts, can incoming sync `PContent` preempt it?

**No — not on the same GeckoMain thread, and not from within `Run()`.**

Mechanism, step by step:

1. The transport side receives an incoming message and calls
   `MessageChannel::OnMessageReceivedFromLink` (`MessageChannel.cpp:992-1129`). It creates a
   `MessageTask`, inserts it in `mPending` (`:1112-1113`), and calls `task->Post()` (`:1128`).
2. `MessageTask::Post()` dispatches the task to `Channel()->mWorkerThread` with
   `Dispatch(do_AddRef(this))` (`MessageChannel.cpp:1653-1662`). For the `PContent` parent actor
   that worker thread is the main thread: `ContentParent` handlers such as
   `RecvInitializeFamily` (`dom/ipc/ContentParent.cpp:5732-5739`) call the main-thread-only
   `gfxPlatformFontList` APIs, and the main-thread pump asserts `NS_IsMainThread()`
   (`MessagePump.cpp:66-70`).
3. `MessageTask::Run()` (`MessageChannel.cpp:1573-1623`) calls `Channel()->RunMessage(...)` (`:1614`),
   which dispatches the message (`RunMessage` → `DispatchMessage`, `:1501-1512`, `:1685-1751`).
   For a sync message, `DispatchMessage` calls `DispatchSyncMessage` (`:1720-1721`), which invokes
   `aProxy->Get()->OnMessageReceived(aMsg, aReply)` (`:1753-1771`) — i.e. the generated
   `RecvInitializeFamily` handler. The reply is sent only after the handler returns
   (`:1729-1750`).
4. All of steps 2–3 require the GeckoMain event loop to run that `MessageTask`. While
   `LoadCmapsRunnable::Run()` is executing, the loop is inside
   `MessageLoop::RunTask`'s `task->Run()` call (`message_loop.cc:493-508`). `RunTask` sets
   `nestable_tasks_allowed_ = false` before the call and restores it only after the call returns
   (`:496`, `:507`). `DoWork()` is likewise gated on `nestable_tasks_allowed_` (`:566-570`).
   Therefore no other queued task — including a sync IPC `MessageTask` — is dispatched until
   `Run()` returns.
5. `LoadCmapsRunnable::Run()` itself contains no `NS_ProcessNextEvent`, no
   `MessageChannel::ProcessPendingRequests`, no `PeekMessages`, no nested `MessageLoop::Run`, and
   no explicit spin (`gfxPlatformFontList.cpp:1605-1651`). Its only calls are to
   `PlatformFontList()`, `SharedFontList()`, `InitializeFamily(&family, true)`,
   `CancelLoadCmapsTask()`, `InitializeCodepointsWithNoFonts()`, `NotifyUpdatedFonts(false)` and
   `NS_DispatchToMainThreadQueue`. None of those enters an event loop in the parent.

Nuance about `ShouldDeferMessage` (`MessageChannel.cpp:905-940`): while the *parent itself* is
blocked in a sync `Send()`, nested messages of higher nesting level (or same-level messages from
the child) are dispatched immediately (`:1064`, `:1094-1121`, `:1324-1340`). But that requires
the parent thread to be inside `MessageChannel::Send()`, which cannot simultaneously be executing
`LoadCmapsRunnable::Run()`. The IPDL design comment at `MessageChannel.cpp:75-76` further states
the parent is not allowed to send NOT_NESTED sync messages specifically to avoid jank/deadlock
from such nesting. So this nested-dispatch path is irrelevant to an idle runnable's body.

Another nuance: the *content* process can dispatch nested messages while it is the one blocked in
sync `Send(InitializeFamily)` (`MessageChannel.cpp:62-85`, `:1324-1340`). That is a different
process and a different thread state; it does not let the content process preempt the parent's
idle task. The child's call is `dom::ContentChild::GetSingleton()->SendInitializeFamily(...)`
(`gfxPlatformFontList.cpp:1978-1981`); the parent-side handler is
`ContentParent::RecvInitializeFamily` (`dom/ipc/ContentParent.cpp:5732-5739`). The message is
declared `sync InitializeFamily(uint32_t aGeneration, uint32_t aFamilyIndex, bool aLoadCmaps);`
at `dom/ipc/PContent.ipdl:1544-1545`, precisely because the child cannot finish font matching until
the parent populates the family (`:1538-1542`). `StartCmapLoading`, by contrast, is
`async` (`:1613`) and therefore cannot block the child at all.

## Does message priority matter only after the current task yields?

**Yes.** The IPC priority mapping (`MessageChannel.cpp:1518-1536`, `:1544`, `:1664-1668`) is an
attribute of `MessageTask` objects sitting in the event queue. It influences which queued task
the main thread picks next. It has no effect on a runnable already in `Run()` because there is no
preemption. Likewise, `EventQueuePriority::Idle` determines that `LoadCmapsRunnable` is picked
late (after regular events and delayed work), not that it can be interrupted early.

Concrete example from the pinned protocol: `async RebuildFontList` is explicitly annotated
`[Priority=mediumhigh]` (`dom/ipc/PContent.ipdl:769`), so its `MessageTask` maps to
`nsIRunnablePriority::PRIORITY_MEDIUMHIGH` (`MessageChannel.cpp:1528-1529`). The final action of a
completed cmap scan is `ContentParent::NotifyUpdatedFonts(false)`
(`gfxPlatformFontList.cpp:1647`), which sends `RebuildFontList(false)` to all live children
(`dom/ipc/ContentParent.cpp:5282-5288`). That send happens **at the very end of** `Run()`; its
priority cannot make it interrupt the family initialization that precedes it. `InitializeFamily`
itself has no explicit `[Priority=...]` annotation (`PContent.ipdl:1544-1545`).

A second, separate priority notion is the IPDL *nesting level* used by `ShouldDeferMessage`
(`MessageChannel.cpp:905-940`) and the channel design comment (`:54-103`). That governs which
incoming messages may be delivered *while blocked in a sync send*; it is unrelated to the XPCOM
idle/normal queue priority and again is not consulted by `LoadCmapsRunnable::Run()`.

## Does the idle runnable return only after the full family operation?

**Yes.** `LoadCmapsRunnable::Run()` (`gfxPlatformFontList.cpp:1605-1651`) after its guards enters
`while (mIndex < numFamilies)` (`:1623-1636`), advances the cursor (`:1624`), skips already-fully-
initialized families (`:1625-1628`), calls `(void)pfl->InitializeFamily(&family, true)` (`:1630`),
and `break`s (`:1635`). There is no deadline check, no `NS_ProcessNextEvent`, no per-face
bail-out, and no early return from the loop. The only early returns are the pre-work guards
(shutdown `:1606-1608`, no shared list `:1612-1614`, generation mismatch `:1615-1617`, index out
of range `:1619-1621`). It returns to the event loop only after either:

- the first non-fully-initialized family has been completely processed by
  `InitializeFamily(&family, true)`, or
- the scan has advanced to `numFamilies` without finding such a family (all skipped cheaply).

Then and only then does it repost itself (`:1640-1642`) or finish and notify (`:1643-1648`).
"One family per `Run()`" therefore means **one complete family operation per `Run()`**, not one
face and not a time-sliced operation. `InitializeFamily` on the parent
(`gfxPlatformFontList.cpp:1962-2018`) either calls `GetFacesInitDataForFamily` + `AddFaces`
(`:1984-1988`) or loops over every face calling `CreateFontEntry(...)->ReadCMAP()` when faces
already exist but cmaps are missing (`:1995-2010`), then calls `SetupFamilyCharMap` (`:2013-2015`);
none of those steps yields.

Cancellation does not change this: `CancelLoadCmapsTask()` is just
`mLoadCmapsRunnable = nullptr` (`gfxPlatformFontList.cpp:1662-1664`) and the runnable is an
`IdleRunnable`, not a `CancelableIdleRunnable` (`xpcom/threads/nsThreadUtils.h:450-461`,
`:463-478`). A `do_AddRef(this)`-reposted runnable already in the queue still runs; the
generation guard at `gfxPlatformFontList.cpp:1615-1617` is what makes a stale run harmless after a
font-list rebuild.

## DirectWrite blocking implications (Windows)

The family operation executed inside the idle runnable reaches DirectWrite synchronously on
GeckoMain:

- `gfxPlatformFontList::InitializeFamily` → `GetFacesInitDataForFamily` (`gfxPlatformFontList.cpp:1987`).
- `gfxDWriteFontList::GetFacesInitDataForFamily` (`gfxDWriteFontList.cpp:1456-1539`) iterates
  `family->GetFontCount()` (`:1470`) and, with `aLoadCmaps == true`, calls
  `dwFont->CreateFontFace(getter_AddRefs(dwFontFace))` (`:1497`), `TryGetFontTable(kCMAP, ...)`
  (`:1508-1510`) and `gfxFontUtils::ReadCMAP(...)` (`:1513`) for each face.
- The parent's per-face fallback loop (`gfxPlatformFontList.cpp:1995-2010`) similarly calls
  `fe->ReadCMAP()`, whose DirectWrite implementation has the profiler label
  `gfxDWriteFontEntry::ReadCMAP` (`gfxDWriteFontList.cpp:505-506`) and does its own
  `AutoTable`/`gfxFontUtils::ReadCMAP` work (`:521-533`).

Because GeckoMain is a single run-to-completion thread, any stall in `IDWriteFontFace` creation,
font-table retrieval, or the surrounding OS calls blocks **all** main-thread work for the duration
of that one family operation: layout, input, and IPC handlers alike. An incoming *sync*
`PContent::InitializeFamily` from a content process can be *received* by the IPC transport thread
while this is happening (`MessageChannel.cpp:992-1129` runs under the channel monitor), and its
`MessageTask` is posted to GeckoMain (`:1128`, `:1661`), but its `RecvInitializeFamily` handler
cannot start until `LoadCmapsRunnable::Run()` returns. The child is meanwhile blocked in its sync
`Send()` (`gfxPlatformFontList.cpp:1978-1981`, `MessageChannel.cpp:1324-1340`), so the observed
delay includes the parent's idle-queue wait plus the whole DirectWrite-bound family operation.
The reply is sent only after the handler completes (`MessageChannel.cpp:1729-1750`), extending the
child's stall by any handler work for a different family.

This is head-of-line blocking caused by *non-preemptive run-to-completion execution*, not by IPC
message priority. Existing evidence in this workspace (`analysis/directwrite-blocking-attribution.md`)
attributes the long parent-side samples to `CreateFontFace` and `CopyFontTable` with leaves in
`dwrite.dll`/`ucrtbase.dll`, but the current profile has **no family identity** (see
`analysis/loadcmaps-runnable-source-and-family.md`), so it cannot prove whether the delayed sync
request targeted the same family the idle runnable was processing or a different one.

## Summary of answers

| Question | Answer |
|---|---|
| What makes it idle-priority? | Dispatch to `EventQueuePriority::Idle` via `NS_DispatchToMainThreadQueue` (`:1642`, `:1682-1683`); class derives from `IdleRunnable`/`nsIIdleRunnable` (`nsThreadUtils.h:450-461`). Deadline is recorded but unused (`:1589`, `:1631-1634`, `:1641`). |
| Once `Run()` starts, can incoming sync PContent preempt it? | No. Same GeckoMain thread; `MessageLoop::RunTask` disables nesting during `task->Run()` (`message_loop.cc:493-508`); `Run()` has no spin/yield (`gfxPlatformFontList.cpp:1605-1651`). |
| Is sync IPC dispatched via the same GeckoMain event loop? | Yes. `MessageTask::Post()` → `mWorkerThread->Dispatch` (`MessageChannel.cpp:1653-1662`) → `MessageTask::Run()` (`:1573-1623`) → `DispatchMessage` (`:1685-1751`) → `DispatchSyncMessage` → `OnMessageReceived` (`:1753-1771`). |
| Can the event loop process inside the current runnable? | Only if the runnable explicitly spins a nested loop. This one does not. Nested processing that occurs inside `MessageChannel::Send()` (`:1324-1340`, `:1145-1211`) is a different state and is not active during `LoadCmapsRunnable::Run()`. |
| Does it return only after the full family op? | Yes — one complete `InitializeFamily(&family, true)` for one family (`:1630-1635`), or a cheap scan to the end; then repost/finish (`:1640-1648`). |
| Does message priority matter only after the current task yields? | Yes — `nsIRunnablePriority` (`:1518-1536`, `:1664-1668`) and idle-queue placement order *queued* tasks; neither interrupts a running task. Nesting level (`ShouldDeferMessage`, `:905-940`) is a separate sync-send mechanism. |
| DirectWrite implication | A DirectWrite stall inside this one family operation blocks GeckoMain and therefore delays all sync IPC handlers until `Run()` returns; the child's sync wait spans queue delay plus that operation. |

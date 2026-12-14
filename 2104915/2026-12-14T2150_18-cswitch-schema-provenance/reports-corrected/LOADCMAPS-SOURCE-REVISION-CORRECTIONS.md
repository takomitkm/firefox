# LOADCMAPS-SOURCE-REVISION-CORRECTIONS.md

Bug 2104915 — targeted corrections to `LOADCMAPS-RUNNABLE-SOURCE-ROOTCAUSE.md`,
closing four logical gaps the reviewer flagged. This does NOT re-audit; it fixes
specific over-claims and re-derives only what they touch. No push / build / GHA /
Bugzilla / school / original-data changes. Sources: pinned rev `935724ec422`
(`evidence-gecko/`) + session-09 analysis (`fontipc-loadcmaps-investigation/analysis/`).

---

## Part 1 — TX3/TX4 family identity: **NOT VERIFIED** (prior report over-claimed)

My prior report (§3) asserted a causal story:
> "familyX was already fully initialized by the earlier Run(familyY) pass → handler hit
> `if (!IsInitialized() || aLoadCmaps)` (:3225) and returned immediately (0.032 ms)."

**This is unsupported and partially self-contradictory.** Two independent problems:

1. **Identity is unavailable.** session-09's own `family-overlap-analysis.md` already
   states, verbatim: *"Exhaustive profile search … found no family index/name/generation
   fields in the 12 `PContent::Msg_InitializeFamily` markers (payload is only
   `{"type":"StackMarker"}`) … Neither the background family nor the requested family
   can be named from the current profile."* The same for `StartCmapLoading` markers
   (`content-initiated-loader.md`). So **I inferred identity from timing — exactly what
   the brief forbids.** My prior report contradicted session-09's explicit UNKNOWN.

2. **The "different family Y initialized X" chain is not even coherent.** If Run() blocks
   on family **Y ≠ X** (my story), that pass does NOT initialize X, so X could not be
   "already initialized by the blocking runnable." The ~0 handler could instead mean:
   X was initialized by an *earlier* Run pass (Scenario A-'), by a prior sync handler for
   the same child, or via async `SetCharacterMap`/`SetupFamilyCharMap`. session-09 lists
   Scenario A (same) vs B (different) as an **open question**; "near-zero handler alone
   cannot distinguish them" (`family-overlap-analysis.md`).

### Corrected TX3/TX4 table (every field, honest status)

| Field | TX3 | TX4 | Evidence tier |
|---|---|---|---|
| seqno (parent) | **−55** | **−57** | OBSERVED (`cross-capture-blocking-summary.md` — the profile DOES carry seqno) |
| IPC request familyIndex | **UNKNOWN** | **UNKNOWN** | NOT VERIFIED — not in `{"type":"StackMarker"}` payload |
| IPC request family key/name | **UNKNOWN** | **UNKNOWN** | NOT VERIFIED |
| **aLoadCmaps** | **false** | **true** | **OBSERVED-by-symbolication** (`callpath-and-sample-reconciliation.md`: TX3 sender = `WhichPrefFontSupportsChar`→`InitializeFamily(fam)` default false; TX4 = `SearchAllFontsForChar`→`InitializeFamily(this,true)` SharedFontList.cpp:517). **My prior report said TX3=aLoadCmaps-true/explicit-CSS — WRONG.** |
| content path | `FindFontForChar → **WhichPrefFontSupportsChar**` (gfxTextRun.cpp:4118) | `FindFontForChar → CommonFontFallback → **SearchAllFontsForChar**` (SharedFontList.cpp:517) | OBSERVED (symbolized stacks) |
| loadTaskRunId | N/A (absent in stock profile; a v3-build concept) | same | NOT AVAILABLE |
| Runnable familyIndex/key/name | **UNKNOWN** | **UNKNOWN** | NOT VERIFIED |
| blocking runnable start/end | loader spans parent 1529.6–2699.5 ms (one family per `Run()`; individual Run() boundaries not in markers) | same | PARTIAL (aggregate range only) |
| dispatched at run boundary? | TX3 T4=1757.491 "exactly at a loader run boundary" | TX4 T4=1872.823 "next run boundary" | OBSERVED (session-09 timing) |
| family initialized before request? | **UNKNOWN** | **UNKNOWN** | NOT VERIFIED |
| family initialized by blocking runnable? | **UNKNOWN** | **UNKNOWN** | NOT VERIFIED |
| handler fast-path source branch | **two DIFFERENT branches — see below** | | PROVEN (source) |

### The fast-path branch is NOT the same for TX3 and TX4 (prior report conflated them)

- **TX3 (aLoadCmaps=false):** uint32 overload guard `if (!family->IsInitialized() ||
  aLoadCmaps)` (gfxPlatformFontList.cpp:3225). With aLoadCmaps=false this reduces to
  `if (!IsInitialized())`. Handler ~0 ⇒ at dispatch `family->IsInitialized()` was already
  **true**. For a **content** request that is *possible without any InitializeFamily work
  being re-run*: the child's `IsInitialized` bit comes from the shared fontlist, and the
  parent had initialized the family during the loader. **But identity is still UNKNOWN**, so
  this stays an inference, not a proof.
- **TX4 (aLoadCmaps=true):** the guard `|| aLoadCmaps` is **always true** → it **never**
  short-circuits; it ALWAYS enters `InitializeFamily(family, true)`. So the ~0 handler for
  TX4 is **not** the :3225 short-circuit — it's the *inner* fast paths: (a) the already-
  initialized `else` branch only loads cmaps for faces where `face->mCharacterMap.IsNull()`
  (:1998-1999, and `ReadCMAP` early-returns on `HasCharacterMap()` gfxDWriteFontList.cpp:509),
  and (b) `SetupFamilyCharMap` returns immediately when `mCharacterMap` is non-null
  (SharedFontList.cpp:641). **My prior report wrongly attributed TX4's fast exit to the same
  :3225 branch as TX3.** The correct statement: for aLoadCmaps=true, "already initialized"
  does NOT skip work; TX4 was ~0 only because the per-face cmaps and the family aggregate
  were already populated. This is exactly the subtlety the reviewer flagged.

**Revised tier:** TX3/TX4 = **dispatch/HOL-dominated, mechanism PROVEN (thread serialization),
cause-of-fast-handler = NOT VERIFIED (family identity absent)**. Do not claim "Run(Y)
initialized X".

---

## Part 2 — r1 glyph-fallback path: **sync**, distinct from the async preload

My prior report's §1 wrote the r1 chain as:
```
GlobalFontFallback → StartCmapLoadingFromFamily → SendStartCmapLoading (ASYNC)
```
That is **the wrong operation for the r1 stall.** r1's measured 922.91 ms is a single
**SYNC** `PContent::Msg_InitializeFamily`. I conflated two different PContent messages.
Two separate, correct call graphs:

```
[SYNC — the actual stall path; r1 922.91 ms, GHA TX4/TX6]
content: gfxFontGroup::FindFontForChar / AddFamilyToFontList
  → gfxFontGroup::WhichPrefFontSupportsChar (gfxTextRun.cpp:4117-4118) InitializeFamily(fam)     aLoadCmaps=false
    OR CommonFontFallback→SystemFindFontForChar→WhichSystemFontSupportsChar
      → Family::SearchAllFontsForChar (SharedFontList.cpp:517) InitializeFamily(this, true)      aLoadCmaps=true
  → gfxPlatformFontList::InitializeFamily(Family*,bool) pointer overload (:1962)
      child branch (:1978-1980):
        → ContentChild::SendInitializeFamily(gen, index, aLoadCmaps)   ***SYNC***  (PContent.ipdl:1544)
        → content thread BLOCKS in MessageChannel::Send()

[ASYNC — cmap PRELOAD hint; a different message, NOT the stall]
content: GlobalFontFallback (:1431) loop, per family i (:1470-1495):
  if (!IsFullyInitialized() && StaticPrefs::gfx_font_rendering_fallback_async() && !parent):   (:1487)
    → StartCmapLoadingFromFamily(i) (:1558)
        → ContentChild::SendStartCmapLoading(gen, i)   ***ASYNC*** (PContent.ipdl:1613)
  else:
    → Family::SearchAllFontsForChar(...)   (the SYNC path above)
```

### The five required answers

1. **Exact r1 stack:** r1's dominant InitializeFamily caller, per the Bugzilla comment-2/4
   text and symbolized content stacks, is `FindFontForChar → SearchAllFontsForChar →
   InitializeFamily(...,true) → SendInitializeFamily` — **SYNC**, aLoadCmaps=true.
2. **Source caller of `SendInitializeFamily`:** only ONE site —
   `gfxPlatformFontList::InitializeFamily(Family*,bool)` pointer overload, child branch
   (:1979). Reached from AddFamilyToFontList (gfxTextRun.cpp:2120),
   WhichPrefFontSupportsChar (:4118), and `Family::SearchAllFontsForChar`
   (SharedFontList.cpp:517). All pass through :1962.
3. **Source caller of `SendStartCmapLoading`:** `gfxPlatformFontList::StartCmapLoadingFromFamily`
   (:1573, child branch), itself called from the `GlobalFontFallback` loop (:1491) **only
   under the async pref**, plus `StartCmapLoadingRunnable` (:1548). This is the ASYNC preload,
   a separate message — not the stall.
4. **`gfx_font_rendering_fallback_async` in the tested environment:** the r1 profile
   *contains both* — I scanned `profile-runr1.json`: **5 `StartCmapLoading` markers** and
   **≥50 `InitializeFamily`** frames. So in r1 the pref was **on** (async preload fired) AND
   the sync `SearchAllFontsForChar→InitializeFamily` path still ran and blocked. The async
   pref does not replace the sync init; the two coexist. **NOT directly read** from a
   marker/config (`meta.configuration` has no such field) → **INFERRED from co-occurrence**;
   exact bool value = NOT VERIFIED.
5. **Was r1 at pinned rev 935724ec422?** **PROVEN same-build:** r1's xul.dll breakpadId =
   `1E17D5D760F3980C4C4C44205044422E1`, **identical** to GHA `cold_live_1` (recorded in
   `validated-ipc-timeline.md`/symbol maps) and pilot5's build. Same Firefox 162 binary.
   (HG changeset mapping was proven byte-for-byte in an earlier session.)

**Correction to prior report:** r1 = **sync** InitializeFamily (glyph fallback); the async
`StartCmapLoading` is a *separate preload message that r1 also emitted* but is **not** the
922.91 ms stall. Do not label the async preload as the sync fallback path.

---

## Part 3 — HOL mechanism, stated precisely (the flag is NOT the whole story)

Prior §8 said "`nestable_tasks_allowed_=false` (message_loop.cc:496) → HOL", which
over-attributes to one boolean. The four concepts are distinct:

| concept | source | role here |
|---|---|---|
| **Event-loop run-to-completion** | `MessageLoop::DoWork`/`RunTask` runs one task then returns to the pump | **Primary driver**: GeckoMain is single-threaded; while `LoadCmapsRunnable::Run()` occupies it, no other GeckoMain task (incl. the IPC `MessageTask`) can start. |
| **`nestable_tasks_allowed_=false`** | message_loop.cc:496/507 | **Secondary, not the cause of THIS HOL.** It prevents *re-entrant nested* loops during a task; the sync-IPC MessageTask is dispatched by the normal pump between tasks, not by nesting. So even with nesting allowed, the IPC task would still wait for Run() to return — because there is only one thread and it is busy. Attributing the wait to the flag alone is **wrong**. |
| **Queue priority** | `LoadCmapsRunnable` posted at `EventQueuePriority::Idle` (:1682); the incoming IPC `MessageTask` is `PRIORITY_NORMAL` (MessageChannel.cpp:1522, `mPriority = ToRunnablePriority(message->priority())` normal for InitializeFamily) | **Consequence, not the blocker of THIS wait**: idle < normal means *once idle work is scheduled, normal IPC outranks the NEXT idle repost*, but it does NOT preempt a *currently running* task. The running Run() still holds the thread; the IPC queues behind it. Priority only helps the IPC get picked promptly at the next turn (which it does — handler runs right at the boundary, T4). |
| **Actual IPC dispatch delay (T2→T4)** | session-09 measurement | = (time parent I/O received the msg) → (GeckoMain finished current `Run()` and ran the MessageTask). Dominated by *one family's Run() duration*, then normal queue handoff. OBSERVED (197.1 / 64.0 ms) for TX3/TX4. |

**Corrected one-line mechanism:** head-of-line = **single-threaded main-thread
run-to-completion**: the idle-priority `LoadCmapsRunnable::Run()` initializes one family,
and during that synchronous work the normal-priority sync-IPC `MessageTask` cannot be
picked up because GeckoMain is occupied (not because of the nestable flag, not lock
contention). At Run()'s return, the IPC task dispatches immediately (T4 at the run
boundary), which is why the *handler* is ~0 for TX3 (short-circuit) and non-zero only
for TX4 (real per-face/cmap work) / TX6 (24.7 ms). **PROVEN (mechanism)**; per-family Run()
wall-split inside → NOT VERIFIED.

---

## Part 4 — Fix options (A–D), with C/D safety analysis

Evaluated separately; none is recommended for implementation (that is a later, gated
decision). This only judges *feasibility risk*.

| | approach | risk / feasibility |
|---|---|---|
| **A** | Keep GeckoMain, yield more often (honor `mDeadline`; bug 1936489 says current deadline-use was a regression) | LOW risk (existing code already has the deadline field, gfxPlatformFontList.cpp:1589). Does NOT fix TX3/TX4 HOL fully (a single big family still blocks the thread); reduces worst-case chunk. Re-tune, not redesign. |
| **B** | Do not start/schedule background cmap preload while a foreground sync init is pending | MED. Content already does both (Part 2 Q4). A parent-side "sync init pending" guard would need state the loader checks; simplest is not posting LoadCmapsRunnable when a RecvInitializeFamily is queued. Avoids self-inflicted HOL (session-09 `content-initiated-loader.md`: the same child triggered the loader then queued behind it). Low blast radius. |
| **C** | Move DWrite/cmap work off GeckoMain | **HIGH / NOT SAFE as a naive move** — see analysis below. |
| **D** | Replace sync init with async protocol | **HIGH** — see below; changes the IPDL contract + all callers. |

### C — thread-move safety analysis (must not assume DWrite/structures are movable)
- **Font entry lifetime:** `gfxFontEntry` is `RefPtr`-managed but created/held under the
  platform-fontlist model; `CreateFontEntry(face, aFamily)` (gfxPlatformFontList.cpp:2003)
  feeds `mFontEntries` (a locked hash, :2044). Creating a transient entry off-thread then
  publishing races the `mLock`-guarded table.
- **Character map ownership:** `gfxCharacterMap`/`SharedBitSet` is written by ReadCMAP then
  handed to shared memory via `GetShmemCharMap` — the map object is normally owned by its
  creator thread until published (`FindCharMap` comment: "the only way for a reference …
  to be acquired by another thread", :2160). Moving the parse off-thread changes the owner.
- **Shared memory publication:** `Family::AddFaces` / `SetupFamilyCharMap` allocate from the
  FontList arena (`aList->Alloc`) — the arena is **not** documented as thread-safe for
  concurrent alloc; publishing must serialize back to the main/init thread.
- **Family init state:** `mFaceCount` is atomic but `IsInitialized()/IsFullyInitialized()`
  transitions and `AddFaces` (SharedFontList.cpp:209, `MOZ_ASSERT(XRE_IsParentProcess())`)
  assume the parent main thread. Off-thread would break that assert invariant.
- **Existing cross-thread cmap handoff:** Gecko ALREADY does off-thread init safely via
  `sInitFontListThread` (gfxPlatformFontList.cpp:303, gated by
  `gfx_font_list_omt_enabled`), and content→parent `SetCharacterMap` is **async**
  (PContent.ipdl:1564). **The safe pattern is: worker computes the cmap, then posts it back
  to the owning thread for publish** — do NOT move the DWrite `CreateFontFace` object graph
  or the arena alloc off-thread. So C is feasible **only** as "compute-in-worker, publish-
  on-main," reusing the existing omt machinery; a wholesale move is unsafe.

### D — async-protocol safety analysis
- `InitializeFamily` is `sync` because callers need the family *ready before returning the
  text-run*. Making it async requires every caller (AddFamilyToFontList :2120,
  WhichPrefFontSupportsChar :4118, SearchAllFontsForChar :517) to tolerate a not-yet-
  initialized family and re-flow when the cmap arrives — which is exactly what the async
  `fallback.async` + `StartCmapLoading` path does for *fallback*. Extending it to the sync
  callers is a behavior change (first paint may lack glyph metrics → reflow), not a drop-in.
- Synchronization/concurrent lookup: the shared fontlist readers (child content process)
  must not observe a half-initialized family; currently the sync handshake is the barrier.
  Async needs an epoch/sequence guard (generation already exists) and a re-flow notify.
- Verdict: D is the architecturally "right" long-term fix (matches bug 2052450's async
  direction) but is the largest change and must not be assumed safe.

**No thread move is prescribed.** The evidence-supported, low-risk directions are A and B;
C/D need the omt/async-publish pattern reused, not a naive relocation.

---

## Part 5 — B1 preflight (no-build stock CSwitch experiment)

Objective: determine whether TX3 (197 ms dispatch) and TX6 (24.7 ms handler) have
different OS-level execution profiles. **Do not claim CSwitch alone identifies DWrite/disk**
— correlate by (timestamp, TID, FileObject, stack).

### Critical preflight (resolves a real doubt I must not hide — NOW RESOLVED)
**UPDATE 2026-12-14 decoder audit: the "0 CSwitch" conclusion below is RETRACTED.**
CSwitch events ARE present (Thread GUID `{3d6fa8d1…}` opcode 36, raw `BinaryEventData`);
identity + parent-GM switch counts PROVEN, fine wait-reason semantics NOT VERIFIED.
See `LOADCMAPS-CSWITCH-DECODER-AND-DYNAMIC-BRANCH-AUDIT.md`. The B1 preflight below
is superseded by the new audit's §6. Text retained for lineage only.

My earlier "0 CSwitch in pilot5" rested on (a) whole-file string grep `OldThreadId`=0 and
(b) name-based `kernel_full2` `cswitch present: False`. The first numeric pass
(`kernel_full.py`) did show a numeric `Opcode='36'` = 52,305 — and **36 is the kernel
CSwitch opcode**, so I must confirm it isn't a real CSwitch I mis-keyed. I ran a **bounded
field-level probe** (`scripts/_probe36b.py`, first 500 MB, 249,425 kernel events):
**0 events carry any CSwitch-exclusive field** (`OldThreadWaitReason`/`OldThreadState`/
`OldThreadId`/`NewThreadId`). The opcodes present are Stack/ReadyThread/VirtualAlloc*/
OperationEnd/SampleProf/Read/Create/… So CSwitch was genuinely not written. **This is
field-based (robust), not string-based** — but it is only 500 MB of a 10 GB trace; treat the
"0" as strong-but-partial. **B1 must explicitly re-verify on a fresh capture.**

### Preflight procedure (run BEFORE any full cold capture)
1. **Confirm the WPRP requests CSwitch.** `scripts/FFIPC.wprp` already lists
   `<Keyword Value="CSwitch" />` + `<Stack Value="CSwitch" />`. Verify it parses:
   `wpr -profiles <path>` shows the profile. (Earlier failure used the wrong
   profile reference form; correct ref is `!FFIPC`.)
2. **Disposable 3–5 s stock capture** on the warm local fixture, Firefox as normal user,
   ETW control elevated only (gsudo <bat>), same as pilot5. No Bugzilla/build/push.
3. **Decode**: `tracerpt <etl> -of XML -o probe.xml`.
4. **Verify CSwitch actually landed**: bounded probe asserting
   `RenderingInfo/Opcode=='CSwitch'` OR presence of `OldThreadWaitReason`/`OldThreadState`
   fields, with `OldThreadId`/`NewThreadId` populated, and ≥1 event on the parent TID.
   - If **present** → proceed to full capture.
   - If **absent again** → the WPR keyword isn't emitting on this host; switch method to a
     **real-time consumer** (`logman`/`PerfView`/xperf with explicit `-on CSWITCH`) and
     re-verify before any cold run. Do NOT run the expensive cold-VM capture on an
     unverified collector.
5. **Only then**: cold-VM snapshot, stock FF162 + `MOZ_PROFILER_STARTUP_FEATURES=
   ipcmessages,stackwalk,processcpu,seqstyle`, full capture, revert VM between reps.

### Collect (per the brief) + join keys
- **CSwitch**: `OldThreadId`/`NewThreadId`/`OldThreadState`/`OldThreadWaitReason`/
  `OldThreadWaitMode`/`NewThreadPriority`/`TimeStamp`/stack. Attribute thread→pid via the
  Process/Thread lifecycle (`Start`/`End`/`DCStart`/`DCEnd`) lifetime map, not a bare TID.
- **ReadyThread**: `TThreadId` (+ became-runnable time; NOT a wait reason).
- **HardFault**: `TThreadId`/`FileObject`/`ReadOffset`/`ByteCount`.
- **FileIO**: `Create`(`FileObject`,`OpenPath`)/`Name`/`ReadWrite`(→`FileRundown` for
  pre-capture-mapped files, as established) /`Close`.
- **DiskIO**: `IrpPtr`/`DiskNumber`/`IoSize` (disk-read confirmation).
- **Process/thread lifecycle** for TID→PID + liveness.
- **Parent GeckoMain CSwitch stacks** where captured.

### Verification criteria (what "success" means)
- ≥1 CSwitch event on parent GeckoMain within the IPC T2→T4 window, with a parseable
  `OldThreadWaitReason`.
- For TX3-like waits: if the parent thread's out-of-runnable wait-reason is **Execution/
  (running)** it was CPU-bound (cmap parse / DWrite compute); if **PageIn / EventPair /
  Mutant / LpcReply** it was blocked on I/O or a (fontcache/DWrite) wait — that is the
  disk-vs-CPU-vs-lock distinction the leaf needs. Correlate the block window against
  `FileIO Read`/`HardFault` FileObjects and against profiler `seqno`/`chan`.
- ReadyThread alone is NOT sufficient (became-runnable ≠ wait cause) — always pair with CSwitch.

---

## Corrected final judgment (this round only)

| claim | prior | corrected |
|---|---|---|
| TX3/TX4 handler fast exit | "family already init by Run(Y), :3225 short-circuit" | TX3 = `!IsInitialized()` short-circuit (aLoadCmaps=false); TX4 = per-face cmap/aggregate already populated (aLoadCmaps=true never short-circuits at :3225). **Family identity NOT VERIFIED.** |
| r1 stall operation | async `StartCmapLoading` | **sync `SendInitializeFamily`** (aLoadCmaps=true via SearchAllFontsForChar). Async preload coexists but is not the stall. |
| r1 path taxonomy | (used GHA's; TX3 lumped as SearchAllFonts) | GHA TX1/2=AddFamilyToFontList(false); **TX3=WhichPrefFontSupportsChar(false)**; TX4/6=SearchAllFontsForChar(true); TX5 unobservable (r1/GHA are separate captures). |
| HOL cause | nestable_tasks_allowed_ flag | **main-thread run-to-completion** (single thread busy in Run()); flag + priority are secondary. |
| CSwitch absent | string grep | **field-level probe** confirms (strong, partial-window); B1 must re-verify. |
| build identity r1↔pinned | assumed | **PROVEN** via identical xul breakpadId `1E17D5D7…`. |

**PROVEN:** r1 is a sync InitializeFamily stall; sync-vs-async are different messages; HOL =
main-thread serialization; TX6 handler does real per-face cmap/DWrite work; r1/pinned same
build. **NOT VERIFIED:** any family identity (index/name/key) in any archived profile; which
scenario (same/different family) produced TX3/TX4 fast handler; the leaf (disk vs page-in vs
DWrite-service vs CPU). **NOT RUN:** cold×BiDi (exp A), CSwitch-bearing cold capture (exp B1),
compile, GHA.

**Recommendation unchanged and re-affirmed:** B1 (stock CSwitch capture, after the §5 preflight)
is the highest-value next step and needs no build. v3's value is now clearer: **only a v3
build can name the family and the loadTaskRunId** that §1 shows are fundamentally absent from
every archived profile — so if the cold CSwitch leaf turns out to be font-specific (disk/CPU by
family), v3 + the `path=` increment becomes necessary; if it turns out to be pure scheduling
(any-family HOL), option B may suffice without v3. Still gated on user go-ahead; remote stays
`0241e808`; v2's compile error still means any build must use v3.

# LOADCMAPS-RUNNABLE-SOURCE-ROOTCAUSE.md

Bug 2104915 — source-level root cause of the **GHA cold-capture (profile
`cold_live_1`, parent 8580) parent-side `LoadCmapsRunnable::Run()` head-of-line**.
That capture is **not** a single "explicit-CSS-family" path: its 6 sync
`Msg_InitializeFamily` transactions use *different* callers (TX1/TX2 =
`AddFamilyToFontList` aLoadCmaps=false; **TX3 = `WhichPrefFontSupportsChar`
aLoadCmaps=false**; TX4/TX6 = `SearchAllFontsForChar` aLoadCmaps=true), per
session-09 `callpath-and-sample-reconciliation.md`. The HOL set (TX3/TX4/TX6) is
therefore **not** the explicit-CSS path. Not a re-run of ETW. Not conflating the
three captures.

Sources read at pinned rev `935724ec422abe78319df96b43da22a28b2f6b7d` (hg `37cde210…`),
fetched verbatim to `evidence-gecko/` (gfxPlatformFontList.{cpp,h},
gfxDWriteFontList.{cpp,h}, gfxFontEntry.cpp, gfxFont.cpp, gfxTextRun.cpp, PContent.ipdl,
nsThreadUtils.h, message_loop.cc). All file:line below are that revision unless noted.

**Tier legend:** PROVEN = source/mechanism is determinate. OBSERVED = measured in a
capture (session-09 / pilot5). SUSPECTED = mechanism exists in source but the specific
dominance is not measured. NOT VERIFIED / NOT RUN as labeled. **Parent sample stacks are
1 ms attributions, not function wall-time**; "96.2% of samples inside Run()" is a strong
proxy for a fully-sampled blocked thread, not an exact wall-clock split.

> **⚠ CORRECTED 2026-12-14 (revision-audit round). See
> `LOADCMAPS-SOURCE-REVISION-CORRECTIONS.md` for the evidence. Four fixes in THIS file:**
> 1. **§1** wrongly drew r1 as the *async* `StartCmapLoading` path; r1's 922.91 ms is the
>    **sync** `SendInitializeFamily` (SearchAllFontsForChar, aLoadCmaps=true). Async
>    preload is a separate message that coexists, not the stall.
> 2. **§3** wrongly claimed "Run(Y) initialized X → :3225 short-circuit." **Family identity
>    is NOT VERIFIED** (markers carry only `{"type":"StackMarker"}`); and TX3
>    (aLoadCmaps=**false**, WhichPrefFontSupportsChar) vs TX4 (aLoadCmaps=**true**,
>    never short-circuits at :3225 — its ~0 is per-face cmap/aggregate already populated).
>    TX3 is NOT the "explicit CSS family" path.
> 3. **§2 Q8 / §8** over-attributed HOL to `nestable_tasks_allowed_`; the driver is
>    **single-threaded main-thread run-to-completion** (one thread busy in `Run()`);
>    the flag and idle-vs-normal priority are secondary.
> 4. ~~CSwitch-absent confirmed by field-level probe~~ **RETRACTED 2026-12-14 decoder
>    audit**: CSwitch events ARE present (classic Thread MOF provider, raw BinaryEventData);
>    identity and parent-GM switch counts PROVEN, wait-reason semantics PARTIAL/NOT VERIFIED.
>    See `LOADCMAPS-CSWITCH-DECODER-AND-DYNAMIC-BRANCH-AUDIT.md`.

---

## 1. Call graph (source-accurate)

Two independent entries reach the **same** leaf work; the difference is which thread is
blocked and for how long.

```
[CONTENT main thread — SYNC family init (the actual stall path; r1's 922.91 ms)]
gfxFontGroup::FindFontForChar / AddFamilyToFontList / BuildTextRuns
  → gfxFontGroup::WhichPrefFontSupportsChar        (gfxTextRun.cpp:4117-4118)
        → InitializeFamily(fam)                     aLoadCmaps=FALSE (default)
    OR CommonFontFallback→SystemFindFontForChar→WhichSystemFontSupportsChar
      → gfxFontGroup::FindFontForChar (gfxTextRun.cpp:3647)
        → Family::SearchAllFontsForChar             (SharedFontList.cpp:507)
          → InitializeFamily(this, true)            aLoadCmaps=TRUE  (:517)
    OR gfxFontGroup::AddFamilyToFontList            (gfxTextRun.cpp:2120)
        → InitializeFamily(aFamily)                  aLoadCmaps=FALSE (default)
  → gfxPlatformFontList::InitializeFamily(Family*, bool)  pointer overload (:1962)
      → child branch (:1978-1980):
         → ContentChild::SendInitializeFamily(gen,index,loadCmaps)  **SYNC** (PContent.ipdl:1544)
             → content thread BLOCKS in MessageChannel::Send()

[CONTENT main thread — ASYNC preload (a DIFFERENT message; coexists, not the stall)]
gfxPlatformFontList::GlobalFontFallback loop        (gfxPlatformFontList.cpp:1431, :1470-1495)
  if (!IsFullyInitialized && gfx_font_rendering_fallback_async && !parent) (:1487):
    → StartCmapLoadingFromFamily(i)                 (:1558 → SendStartCmapLoading :1573)
        → ContentChild::SendStartCmapLoading(gen,i)  **ASYNC** (PContent.ipdl:1613)
    (r1's profile contains BOTH: 5 StartCmapLoading + ≥50 InitializeFamily markers)

[PARENT worker I/O thread]
OnMessageReceivedFromLink → MessageTask::Post()       (enqueue)   [v3: ipc task-post]

[PARENT main thread — GeckoMain — ONE of these runs at a time]
(A) LoadCmapsRunnable::Run()                          (gfxPlatformFontList.cpp:1605, IdleRunnable)
    → InitializeFamily(&family, true)                 (:1630 pointer overload)
        → GetFacesInitDataForFamily(aFamily,faceList,true) (DWrite :1456)
            → IDWriteFontFamily::GetFontFamily/GetFont  (:1469/1472)
            → dwFont->CreateFontFace(...)             (:1497)   → DWrite may map font file
            → dwFontFace->TryGetFontTable(kCMAP,...)  (:1508)   → DWrite table fetch (mm/file)
            → gfxFontUtils::ReadCMAP(data,size,...)   (:1513)   → CPU parse
        → aFamily->AddFaces(list, faceList)           (:1988)
        → [aLoadCmaps branch] for each face: CreateFontEntry + fe->ReadCMAP() (:2003-2005)
        → aFamily->SetupFamilyCharMap(list)           (:2014)   → union all faces (CPU)
      → break after ONE family (:1635)
      → if more: repost to Idle queue (:1642); else NotifyUpdatedFonts under pfl->Lock (:1644-1647)

(B) ipc dispatch → RecvInitializeFamily(gen,index,loadCmaps)  (ContentParent.cpp:5732)
    → gfxPlatformFontList::InitializeFamily(gen,index,loadCmaps)  (uint32 overload :3207)
        → InitializeFamily(family, loadCmaps)  → SAME leaf as (A)
    → reply → child unblocks MessageChannel::Send()  → content thread resumes
```

Single shared leaf: **`InitializeFamily(pointer overload)` → DWrite face enumeration +
cmap table fetch + `gfxFontUtils::ReadCMAP` + `SetupFamilyCharMap` union.** Whether the
child waits behind it as the *idle runnable* (dispatch HOL, A) or the *handler itself*
does it (B) is the only difference — see §3.

---

## 2. The 9 per-segment questions (file:line + evidence tier)

1. **Which thread does `Run()` execute on?** Parent **main thread (GeckoMain)**.
   `LoadCmapsRunnable` is an `IdleRunnable` posted via
   `NS_DispatchToMainThreadQueue(..., EventQueuePriority::Idle)`
   (gfxPlatformFontList.cpp:1682–1683, repost :1642). Idle runs on the main thread's
   idle queue. **PROVEN (source).**

2. **Does it synchronously wait on another thread / OS API?** Not on a Gecko thread or a
   lock wait. It runs to completion. It *may* block inside DWrite on the OS
   font-cache service / file I/O (`CreateFontFace`/`TryGetFontTable`, DWrite-internal).
   **PROVEN (no Gecko-thread wait in Run()); the DWrite-internal wait is SUSPECTED.**

3. **File system I/O?** **No explicit Gecko file read.** The only font-table access is
   `IDWriteFontFace::TryGetFontTable` (gfxDWriteFontList.cpp:1508) and `CreateFontFace`
   (:1497) — DWrite-internal. The `MOZ_SEH_EXCEPT` at :1532 comments "Exception (e.g.
   disk i/o error) occurred when DirectWrite tried to use the font resource", confirming
   DWrite does disk I/O under the hood. So: I/O is **indirect via DWrite**, SUSPECTED,
   not a Gecko `read()`.

4. **Page fault / memory mapping?** Same channel: DWrite section-maps font files, so first
   table access faults pages in. pilot5 ETW saw the *parent* thread's HardFaults on
   `\Windows\Fonts\*.ttf` + `DWrite.dll` (OBSERVED, warm). Cost magnitude on cold is
   SUSPECTED; leaf unmeasured (no CSwitch).

5. **Calls DirectWrite?** Yes — `GetFontFamily`, `GetFont`, `CreateFontFace`,
   `TryGetFontTable`, `ReleaseFontTable` (gfxDWriteFontList.cpp:1469–1516) plus
   `gfxDWriteFontEntry::ReadCMAP` (:505) via `CreateFontEntry`→`ReadCMAP`
   (gfxPlatformFontList.cpp:2003-2005). **PROVEN (source).**

6. **Font-list / family / shared lock?** **Only at boundaries, not on the hot DWrite
   path.** `pfl->Lock()` is taken *once* at completion before
   `NotifyUpdatedFonts` (:1644–1648). The `mLock` (gfxPlatformFontList lock) guards
   shmem-charmap insert/lookup (`GetShmemCharMapLocked` :2145, `FindCharMap`) and family
   registry, NOT the DWrite enumeration. The pointer-overload `InitializeFamily`
   (:1962) takes no `mLock`. **PROVEN (source).** ⇒ lock contention is **NOT** the
   head-of-line driver; **thread serialization is** (see Q8).

7. **cmap parse a CPU hotspot?** Plausibly yes: `gfxFontUtils::ReadCMAP` parses each
   face's full cmap (:1513, :529) and `SetupFamilyCharMap` unions all faces into a
   `SharedBitSet` (SharedFontList.cpp:638+). For big families (CJK/emoji/variable
   Segoe UI) this is O(faces × cmap entries) CPU per Run(). **SUSPECTED (source shows
   the cost shape; not profiled per-family).**

8. **Task-queue serialization causing head-of-line?** **This is the mechanism, but the
   precise driver is single-threaded run-to-completion — NOT the `nestable_tasks_allowed_`
   flag.** The incoming sync `RecvInitializeFamily` arrives on the parent I/O thread and is
   posted as a Chromium `MessageTask` to GeckoMain at **normal** priority
   (MessageChannel.cpp:1522/1544). GeckoMain is **one thread**: while
   **`LoadCmapsRunnable::Run()` executes one family** (a synchronous, non-yielding call
   chain), the pump cannot run *any* other task on that thread — the IPC `MessageTask`
   simply has to wait for `Run()` to return. That is run-to-completion, not the nesting
   flag: `MessageLoop::RunTask` setting `nestable_tasks_allowed_=false`
   (message_loop.cc:496,503) only governs *re-entrant nested* loops (tasks pumped from
   inside a task); it does not dispatch the queued IPC task either way. Queue priority
   (idle runnable vs normal IPC) only affects *which pending task is picked next* once the
   thread is free — it does not preempt the running `Run()`. Net: the child waits ≈
   **one family's full `InitializeFamily` time**, then normal-priority IPC is dispatched
   right at the run boundary (which is exactly what session-09 sees: T4 lands on a run
   boundary, handler ~0 for TX3). **PROVEN (mechanism, source): run-to-completion +
   one-family-per-Run.** The per-family wall split *inside* `Run()` is NOT VERIFIED.
   Magnitude per family =
   SUSPECTED to be dominated by DWrite I/O + ReadCMAP parse (Q3–Q7).

9. **What does the "dispatch wait" (T2→T4) actually contain?** For the parent-local
   split session-09 measured: T2 (parent I/O `transferEnd`, message fully received) →
   T4 (parent `endpoint` proxy at `DispatchMessage`/handler entry) = **time the
   MessageTask sat queued behind a running `LoadCmapsRunnable::Run()`** + queue
   handoff. T4→T8 = the handler's own `InitializeFamily` time. Session-09: 96.2% of the
   1 ms samples landing in T2→T4 are inside `Run()` → the wait is the runnable, not the
   transport. **OBSERVED (session-09, clock-corrected); the per-family wall breakdown
   within Run() is NOT VERIFIED.**

---

## 3. TX3/TX4 vs TX6 — they are DIFFERENT (corrected after the revision audit)

**Capture:** GHA `profile-cold_live_1.json` (parent 8580, content 7960, xul breakpadId
`1E17D5D760F3980C4C4C44205044422E1` — same build as r1). Numbers from session-09
`cross-capture-blocking-summary.md` and `callpath-and-sample-reconciliation.md`. The
**family identity of each transaction is UNKNOWN** (see `family-overlap-analysis.md`) —
markers carry only `{"type":"StackMarker"}` with no index/name/generation. Do NOT infer
family from timing.

| TX | caller path (session-09 symbolized) | aLoadCmaps | dispatch (T2→T4) | handler (T4→T8) | why the handler is ~0 (TX3/TX4) or real work (TX6) |
|---|---|---|---:|---:|---|
| TX1 | `AddFamilyToFontList` | **false** | 6.374 ms | 0.123 ms | (6 samples only; not in the HOL set) |
| TX2 | `AddFamilyToFontList` | **false** | ≤0.4 ms | ~0 | (1 sample) |
| **TX3** | `FindFontForChar → **WhichPrefFontSupportsChar**` (gfxTextRun.cpp:4118) | **false** | **197.125 ms** (196/196 samples in `LoadCmapsRunnable::Run()`) | **0.032 ms** | uint32 overload :3225 `if (!IsInitialized() \|\| aLoadCmaps)` reduces to `if (!IsInitialized())` when aLoadCmaps=false. ~0 handler means `family->IsInitialized()` was already true at dispatch — BUT the mechanism that made it so is **UNKNOWN** (Scenario A: the very `Run(Y)` that blocked us initialized the same X — self-consistent only if Y=X; Scenario B: an *earlier* Run pass; Scenario C: earlier handler; Scenario D: async `SetCharacterMap`/`SetupFamilyCharMap`). **Do NOT assert a specific one from timing.** |
| **TX4** | `FindFontForChar → CommonFontFallback → **SearchAllFontsForChar**` (SharedFontList.cpp:517) | **true** | 64.029 ms (61/64 samples in Run()) | **0.004 ms** | With aLoadCmaps=**true**, the :3225 guard `|| aLoadCmaps` is **always true** → it **never short-circuits**; it *always* enters `InitializeFamily(family,true)`. The ~0 handler is therefore from inner early-outs: (a) the `else` branch's per-face loop only reads cmaps for faces where `face->mCharacterMap.IsNull()` (gfxPlatformFontList.cpp:1998-1999, and `gfxDWriteFontEntry::ReadCMAP` early-returns on `HasCharacterMap()` gfxDWriteFontList.cpp:509); (b) `SetupFamilyCharMap` returns immediately when `mCharacterMap` non-null (SharedFontList.cpp:641). So the family's face list AND all face cmaps AND the family aggregate were already populated. Same UNKNOWN-mechanism caveat. |
| **TX5** | not sampled (0.210 ms < 1 ms) | (n/a) | 0.210 ms | — | NOT OBSERVABLE. |
| **TX6** | `FindFontForChar → CommonFontFallback → **SearchAllFontsForChar**` | **true** | **0.391 ms** (no blocking `Run()` was active) | **24.692 ms** (24/24 samples in `CreateFontFace`) | Different class: no HOL — the handler itself did the DWrite face creation + cmap read + aggregate union. This is a genuine cold per-family init cost, not a queue wait. |

**Two independent costs live under one bug** (my prior report under-differentiated):
- **HOL queue-wait (TX3/TX4):** a *different family's* background `LoadCmapsRunnable::Run()`
  occupies GeckoMain so the sync `MessageTask` cannot dispatch (Part 3 mechanism).
- **Handler CPU/I/O (TX6):** the handler does real DWrite+ReadCMAP work on the requested
  family.

**Which family each TX requested is not knowable from any archived profile** — only a v3
build with `init-begin idx=/key=/name=` (already in v3) plus the recommended `path=`
caller-tag increment can pin that.


**Implication:** two distinct costs live under one bug.
- **Head-of-line (TX3/TX4):** a *background* idle cmap preload serializes ahead of a
  *foreground* sync init — a scheduling artifact. Fix target = priority/interleaving,
  or make the runnable yield to IPC.
- **Handler (TX6):** the requested family genuinely needs a cold DWrite+cmap init of
  ~25 ms. Fix target = avoid the synchronous per-family DWrite init, or prefetch.

Do NOT merge: TX3/TX4 (waiting) vs TX6 (working) need different remedies and
different measurement.

---

## 4. Evidence matrix (leaf-cause candidates × support)

| candidate leaf inside `InitializeFamily` | source site | current support |
|---|---|---|
| **DWrite font-table fetch → file I/O** (disk) | CreateFontFace/TryGetFontTable gfxDWriteFontList.cpp:1497/1508; SEH comment :1533 | SUSPECTED. No DirectWrite ETW provider on host; pilot5 DWrite.dll + .ttf HardFaults are warm/cache (OBSERVED, cheap there). Cold disk cost NOT VERIFIED. |
| **DWrite → page fault / memory mapping** | same | SUSPECTED. pilot5 proved the *object identity* (fonts section-mapped) but on warm cache; cold magnitude NOT RUN (no CSwitch). |
| **cmap parse CPU (`gfxFontUtils::ReadCMAP`)** | :1513, :529; union SetupFamilyCharMap SharedFontList.cpp:638 | SUSPECTED as the *predictable* part (large CJK/emoji/variable families). Not profiled per-family → NOT VERIFIED which fraction of 197/25 ms. |
| **Main-thread serialization / HOL** | message_loop.cc:496; NS_DispatchToMainThreadQueue Idle :1682 | **PROVEN as the TX3/TX4 mechanism** (session-09: handler ~0 while a Run holds the thread). |
| **Font-list lock contention (`mLock`)** | :1644 only at completion; shmem :2145 | **NOT SUPPORTED as HOL driver** — lock not held around DWrite. Could only add latency at the completion boundary (single, brief). |
| **DirectWrite internal lock / fontcache-service ALPC** | OS-internal (dwrite.dll) | NOT VERIFIED (no provider, no CSwitch). A real possibility for the DWrite-side time; cannot be separated from disk/pagemap/CPU with current data. |

Net: the **queue-serialization** head-of-line is PROVEN. **Inside** the blocking
`Run()`/handler, the split among disk / page-in / DWrite-service-wait / cmap-parse-CPU
is **not yet measurable from any capture to date** — that is exactly what a
CSwitch-bearing WPR or the patched build must resolve.

---

## 5. v3 diagnostic coverage audit + minimal increment

v3 (`fontinit-diagnostic.v3.patch`, sha `1055ae9f…`) already emits, per the brief:
channel, generation, familyIndex, aLoadCmaps, and the timing edges. Mapping to the
segments in §1/§3:

| needed segment | v3 marker (thread) | covers? |
|---|---|---|
| request origin / caller path (fallback vs explicit CSS) | child `sync-send-begin`/`-return` + `StartCmapLoading` — **NOT tagged which caller** | **GAP** (see increment 1) |
| task enqueue (parent I/O→main queue) | `ipc task-post seq chan` (7.4 adds chan) | YES (post edge) |
| task dispatch start | `ipc dispatch seq chan sync` (parent) | YES |
| handler start / end | `handler-enter` / `handler-exit` (req,seqno,chan,gen,idx,faces) ContentParent.cpp:5780/5798 | YES |
| runnable start / end / repost | `loadtask enter`/`exit`/`repost`/`complete`/`cancel` with `loadTaskRunId` (gfxPlatformFontList.cpp v3 1622/1711/1716/1724) | YES |
| per-family init begin/end (both runnable & handler share) | `init-begin`/`init-end` (gen,idx,key,name,faces) | YES |
| face enumeration span | `enumerate-begin`/`-end` | YES |
| DWrite file/mapping ops | `create-face-begin/end` (v3 7.3 failure terminal), `cmap-table-begin/end`, `readcmap-begin/skip/end`, `dwrite-enum-begin/end` | YES (bounds; not the OS-internal split) |
| cmap union | `aggregate-begin/end/skip`, `publish-begin/end` (AddFaces) | YES |
| reply completion | `ipc reply seq chan xid` | YES |

The HOL measurement (TX3/TX4) is directly derivable: **queue-wait = `ipc task-run`/
`ipc dispatch` timestamp − `ipc task-post` timestamp on the parent**, and the
blocking runnable is `loadtask enter→exit` on the same tid that overlaps it. v3.7.4
(`chan` on task-post/run) is what makes this join across concurrent channels.
**PROVEN that v3 can separate HOL from handler** (dispatch vs handler-enter→exit).

**Minimal increments (only what the §3 split still lacks):**
1. **`path=` tag on the child send + handler** (1 field, enum: `0=fallback,
   1=cssFamily, 2=asyncCmap`). Without it, r1-vs-pathB attribution is
   stack-inferred. Add at the two known content call sites (GlobalFontFallback
   StartCmapLoadingFromFamily (fallback loop :1493) vs the CSS-family sync send
   (`gfxFontGroup::AddFamilyToFontList → InitializeFamily`, callee :1962) and mirror on the
   parent handler. This is the one field that closes §1 "request origin".
2. **Nothing else is required** for A/B — the leaf split (disk vs CPU) is *not* a
   marker problem, it needs **CSwitch** (§6), so do NOT add file/mapping markers
   (they'd only duplicate what ETW already gives). v3 stays as-is except increment 1.

Every added marker must remain a `PROFILER_MARKER_FMT` instant/interval on the *correct*
thread; concurrency handled by the existing `(seqno, channelHash)` compound key and
`loadTaskRunId`/`requestId` separate namespaces — do not collapse them.

---

## 6. Experiment runbooks (two separate; never merge)

Common: Firefox rev `935724ec422` (or the v3 build for B2), Windows host, **same
snapshot page** (`live-contributors-2026-12-13.html`, sha `c34aadb5…`), ≥3 reps,
parent+content in one capture, external collection only (WPR/ETW +
`MOZ_PROFILER_STARTUP`/`MOZ_PROFILER_SHUTDOWN`); report **transaction count** (pair
phase-2/3) separately from **sample hits**. Cache-coldness via a **fresh VM
snapshot/revert** (deterministic, non-destructive to any shared host) — do NOT flush
the live machine's system cache for convenience.

### Experiment A — is r1's 922.91 ms real or harness? (glyph fallback)
Cells (all fallback-triggering content: CJK/emoji text that forces
`GlobalFontFallback→StartCmapLoadingFromFamily`/`SearchAllFontsForChar`):
- **A1** cold profile + **cold VM cache** + BiDi disabled  ← the missing control
- **A2** cold + cold + BiDi connected, **idle** (no polling)
- **A3** cold + cold + BiDi **polling @ ~400 ms** (r1 cadence, `script.evaluate`+
  `getBoundingClientRect`+computed-style)
- **A4** warm + warm + BiDi disabled
- **A5** warm + warm + BiDi polling (≈ r1)
Decide: if A1 (max IPC) ≈ A3/A5 and ≫ A4 → cold font init is real on the fallback
path. If A3/A5 ≫ A1 and A1 ≈ A4 → the 922.91 ms is **harness**, not font. Record the
parent stacks *inside* the long window (font vs BiDi vs Places) with **CSwitch
enabled this time** (pilot5's WPRP requested CSwitch but produced 0 — switch to
`wpr -start <profile>` realtime or confirm the keyword actually emits).

### Experiment B — what is inside `LoadCmapsRunnable::Run()` / the handler? (explicit CSS)
Same snapshot (mono + system stacks force `AddFamilyToFontList`), fresh-VM cache:
- **B1** stock build: enqueue/dispatch/reply timestamps (profiler `ipcmessages,seqstyle`)
  + **kernel CSwitch + FileIO + HardFault** for parent tid == GeckoMain. Purpose: split
  the 197 ms (TX3) / 25 ms (TX6) into disk-read vs page-fault vs runnable-on-CPU
  vs DWrite-service-wait by CSwitch `OldThreadWaitReason` + FileIO completion.
- **B2** v3 build (+increment 1 `path=`): per-family `init-begin/end`, DWrite
  `create-face/cmap-table/readcmap` bounds, so the *same* leaf is attributed to a
  named family + caller path. Cross-check B1's CSwitch windows against B2's marker
  intervals on the identical fixture.
Decide: (i) confirm TX3/TX4 are queue-wait (task-post→dispatch gap large, handler ~0)
and TX6 is handler-CPU/I-O; (ii) for the *working* case (TX6), whether the time is
disk (CSwitch=PageIn/Disk), page-fault (CSwitch=PageIn + HardFault FileIO), DWrite-
internal (CSwitch=EventPair/LpcReply/Mutant → a fontcache ALPC or DWrite lock), or
pure CPU (thread stays Running). That single distinction picks the fix (prefetch vs
async vs cache-warm vs Gecko scheduling) and is currently **NOT VERIFIED**.

---

## 7. Magpie conclusion

Pinned CSS (docs.css:72 body, :76 mono) is a **conventional cross-platform system
stack**; the families the parent actually initializes (Segoe UI, Consolas, Calibri,
fallback CJK/emoji) are the **first-registered** Windows families of exactly those
declarations. Nothing in the source path is CSS-specific or pathological:
- Many distinct `InitializeFamily` transactions ≈ one per visible CSS family + the
  fallback families the wall's CJK/emoji text triggers — **normal** for a page that
  renders a large contributors grid with `<code>`/CJK.
- Page volume *amplifies* how early/often text-run construction forces font
  resolution, but does not cause an abnormal font request.

⇒ **Magpie needs no change** for this bug. The cost is on the **Gecko font
initialization + main-thread scheduling** side (head-of-line serialization + cold
per-family DWrite/cmap init). Only revisit if B2 (`path=`) shows a specific
pathological declaration, which nothing so far indicates.

---

## 8. Final judgment + recommendation

**PROVEN:**
- r1 922.91 ms is a real content-side **sync** wait (1 transaction, `SendInitializeFamily`).
- LoadCmapsRunnable runs on the parent main thread, one family/`Run()`, reposted at Idle;
  the queued sync `RecvInitializeFamily` cannot dispatch while it runs because GeckoMain
  is a **single thread executing one task to completion** (run-to-completion;
  `nestable_tasks_allowed_=false` at message_loop.cc:496 only governs nested re-entrancy,
  it is NOT the blocker) → **head-of-line = main-thread serialization, NOT the font-list
  lock and NOT the nesting flag**.
- The leaf work is DWrite face enum + `TryGetFontTable` + `gfxFontUtils::ReadCMAP` +
  `SetupFamilyCharMap` union (exact file:lines §1).
- TX3/TX4 = dispatch-dominated (handler ~0; TX3 short-circuits at :3225 because
  aLoadCmaps=false and the family was already IsInitialized — by a mechanism that is
  UNKNOWN; TX4 has aLoadCmaps=true so it never short-circuits at :3225 and its ~0 handler
  is per-face-cmap/aggregate already populated);
  TX6 = handler-dominated (24.7 ms the requested family's own init). session-09.

**OBSERVED (proxy, not wall-time):** 96.2% of parent samples inside the relevant dispatch
wait are in `Run()` (session-09, `cross-capture-blocking-summary.md`, cold_live_1 + local
warm runs; NOT a wall-clock attribution — samples are 1 ms).

**SUSPECTED / NOT VERIFIED:**
- **Family identity of every transaction (index, key/name, generation) and of the blocking
  `Run()`**: **NOT VERIFIED** in any archived profile — the 12 `Msg_InitializeFamily` and
  the `StartCmapLoading` markers carry only `{"type":"StackMarker"}`. session-09's own
  `family-overlap-analysis.md` states this explicitly. Only a v3 build can name them.
- Whether the same family (A) vs different family (B) produced TX3/TX4's fast handler:
  **NOT VERIFIED** (near-zero handler cannot distinguish; do NOT infer from timing).
- Inside the blocking `Run()`/handler, the split between disk read, page-fault/mapping,
  DWrite-internal service/lock wait, and cmap-parse CPU: **NOT VERIFIED** (pilot5 proved
  font files are section-mapped+faulted on the parent, but only warm — cheap there).
- `gfx_font_rendering_fallback_async` exact value in r1: **NOT VERIFIED** (r1 profile shows
  both 5 `StartCmapLoading` and ≥50 `InitializeFamily` markers, so async preload fired AND
  sync init blocked; `meta.configuration` has no such field).
**NOT RUN:** cold×{BiDi/no-BiDi} on the r1 fallback path (exp A); CSwitch-bearing cold
capture or v3 build to decompose the leaf (exp B); C++ compile; GHA.

**WITHDRAWN:** content-visibility:auto failure (Comment #2).

**Recommendation:**
- **Exp B1 (CSwitch) is the highest-value next step and needs NO build** — one cold VM
  revert + a stock profiler+ETW capture with CSwitch actually landing. It alone answers
  disk vs page-in vs DWrite-wait vs CPU for TX3/TX6, which drives every downstream fix.
- **Exp A** (fallback cold×BiDi, A1) is required before claiming the *headline* 922.91 ms
  is anything other than harness; it currently has no matched control.
- **Push v3 + build is worth it, but gated on B1**: if B1 shows the blocking `Run()` time
  is dominated by DWrite file/page-in (not pure CPU), the patched build adds little and the
  fix is prefetch/async on the Gecko side; if it shows per-family `init` attribution
  matters (which family, fallback vs CSS), v3 + increment 1 (`path=`) is the right
  instrument. v3 itself must replace the on-remote v2 for any build regardless, because
  **remote v2 has a deterministic compile error** (`MarkerTaskEvent` `aStartIndex`) that
  `verify_revision.py` (sha/blob-only) cannot catch.
- I will not push, build, dispatch, or run any capture without explicit go-ahead; the
  commands are in §6. SOURCE_AUDIT PASS ≠ compile PASS.

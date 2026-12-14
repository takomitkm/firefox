# LOADCMAPS-CSWITCH-DECODER-AND-DYNAMIC-BRANCH-AUDIT.md

Bug 2104915 — targeted verification. Preserves all reports/evidence lineage. No new capture, no build, no push, no GHA, no Bugzilla edit, no historical-data change.

> **⚠ SUPERSEDED IN PART by `LOADCMAPS-CSWITCH-SCHEMA-AND-PROVENANCE-RECONCILIATION.md`
> (same date).** That later report corrects: (a) terminology — `{3d6fa8d1…}` is the
> **Thread event class GUID**, NOT a provider GUID; (b) WaitReason names —
> **5=Suspended** (not "ExecutionDelay"), 27=WrResource, 31=WrDispatchInt,
> 32=WrPreempted, 37=MaximumWaitReason (sentinel); (c) **capture provenance** — the
> per-TX CSwitch table below is **pilot5 only** (parent 25436, ETL `dp5/trace.csv`),
> NOT GHA cold (parent 8580, 197 ms TX3 / 24.7 ms TX6) — do not mix them; (d) byte-13
> WaitMode stays **NOT VERIFIED** (state-correlated values 44/100/101, 0/8810 in range).
> Original text retained for lineage; use the newer report as canonical.

**Headline:** the earlier "**0 CSwitch captured in pilot5**" claim was **wrong**. The
52,305 numeric-header-Opcode-36 rows are a mix; a large subset are **real CSwitch
events** from the classic Thread event class, emitted by tracerpt as
undecoded `BinaryEventData` (no MOF/TDH on this host). Event identity is now PROVEN;
the precise 28-byte field map is **PARTIAL / NOT VERIFIED** beyond thread IDs and the
most plausible wait-state bytes. Dynamic-branch claims remain evidence-limited.

---

## 1. Opcode 36 event identity verdict

Whole-trace scan of `etl/dp5/trace.csv` (8,808,123 event blocks), grouping header
`<Opcode>36</Opcode>` by `<EventGuid>` (the authoritative ETW event identity):

| EventGuid (ExtendedTracingInfo) | count | identity |
|---|---:|---|
| `{3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c}` | **1,758,449** | **classic Thread event class** (NOT a provider GUID) — event type/header opcode 36 = **CSwitch** (and other Thread-group events share the GUID) |
| `{90cbdc39-4a3e-11d1-84f4-0000f80464e3}` | **52,304** | classic **FileIo/FileRundown** provider — explains the near-coincidence with the earlier 52,305 count |
| `{b3e675d7-2554-4f18-830b-2762732560de}` | 50,720 | another classic kernel GUID (not Thread) |
| `{9b79ee91-…}`, `{01853a65-…}` | 49 | minor kernel GUIDs |

(Numbers are whole-trace; the earlier "52,305" was the *numeric opcode* bucket from
`kernel_full.py`, dominated by the FileIo GUID, not CSwitch. The earlier bounded
500 MB probe likewise couldn't establish identity.)

### Representative raw event (verbatim, first Opcode-36 Thread-GUID event)

```xml
<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">
  <System>
    <Provider />
    <EventID>0</EventID>
    <Version>5</Version>
    <Level>0</Level>
    <Task>0</Task>
    <Opcode>36</Opcode>
    <Keywords>0x0</Keywords>
    <TimeCreated SystemTime="2026-12-14T09:24:45.248170400+07:59" />
    <Execution ProcessID="4294967295" ThreadID="4294967295" ProcessorID="13" ... />
  </System>
  <BinaryEventData>0000000074720000000B00002565050EE4200200CC13000008000000</BinaryEventData>
  <ExtendedTracingInfo ...>
    <EventGuid>{3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c}</EventGuid>
  </ExtendedTracingInfo>
</Event>
```

Provider identity: `<Provider />` is **empty** (classic kernel provider), GUID comes only
from `ExtendedTracingInfo/EventGuid`. Header PID/TID = `4294967295` sentinel; the real
thread IDs are **inside** the binary payload — exactly the CSwitch convention.

### Comparison with authoritative Windows CSwitch schema

Schema source: `microsoft/perfview` `src/TraceEvent/Parsers/kerneltraceeventparser.mof`,
`class CSwitch:Thread` (EventType 36), and `KernelTraceEventParser.cs`
`CSwitchTraceData` (offsets):

```
class CSwitch:Thread {
  uint32 NewThreadId; uint32 OldThreadId;
  sint8  NewThreadPriority, OldThreadPriority, PreviousCState/SpareByte;
  sint8  OldThreadWaitReason, OldThreadWaitMode, OldThreadState,
         OldThreadWaitIdealProcessor;
  uint32 NewThreadWaitTime;
  uint32 Reserved;                       // non-V1 class -> 24 bytes
}
C# CSwitchTraceData: OldThreadID=GetInt32At(4); NewThreadID = header TID (== int32@0);
  WaitReason=byte@12; WaitMode=byte@13; State=byte@14; NewThreadWaitTime=int32@16.
```

Our captured payloads are uniformly **28 bytes** (`binary lengths: {28: 1,758,449}`),
i.e. 4 bytes longer than the V1 20-byte / non-V1 24-byte schema — likely a later
version with an extra extension field. Empirical validation:

- dword@0 and dword@4 are **plausible TIDs**: among 17,493 parent-related events,
  dword@0 == 30480 or dword@4 == 30480 in exactly the expected old/new populations;
  sample `10770000 …` = `0x7710 = 30480` (parent GeckoMain), sample
  `A0360000 …` = `0x36A0 = 13984` (content-side thread).
- byte@12 has a distribution dominated by `0,5,27,25,31,32` — plausible wait reasons
  (`Executive`, `ExecutionDelay`, … plus extended codes).
- byte@14 is a near-clean thread-state distribution (`5` Waiting, `2` Running,
  `1` Ready, `3` Standby, `7`, small tail).
- byte@13, which the MOF calls WaitMode (expected 0/1), instead holds `44,100,101,36…`
  in most events. **This contradicts the schema at that offset.**

### Verdict table

| Check | Result |
|---|---|
| Provider identity matches kernel Thread events | **N/A — classic provider has no manifest Provider element** (`{3d6fa8d1…}` is the Thread **event class** GUID, not a provider GUID); event identity is established by class GUID + event type 36 |
| Task identity matches Thread | **PASS** (classic provider has no manifest Task; Task=0 is normal; EventType 36 is Thread/CSwitch) |
| Event type matches CSwitch | **PASS** (opcode 36 + Thread GUID + TID-in-payload + 28-byte uniform payload) |
| Payload matches CSwitch schema | **PARTIAL / NOT VERIFIED** (first 20 bytes *shape-compatible*; WaitMode byte contradicts MOF; 28 vs 20/24-byte version mismatch; no independent decoder available) |
| Independent decoder agrees | **NOT RUN / NOT VERIFIED** (PerfView/xperf/WPA/TraceView not installed; TDH returns `ERROR_NOT_FOUND` for this classic provider; `WebFetch` of schema docs timed out) |
| Parent GeckoMain CSwitch events present | **YES** (event identity level: 8,810 switch-outs with OldThreadId=30480; 8,885 switch-ins with NewThreadId=30480) |

**Conclusion:** CSwitch events demonstrably exist and are attributable to parent
GeckoMain by thread IDs. The *wait-reason field mapping* is not safe to assert
without PerfView/WPA; keep the fine-grained reason **NOT VERIFIED**.

---

## 2. Should the previous "CSwitch absent" claims remain?

**NO — they must be retracted.** Three prior claims are invalid:
- `reconciliation-gates.json`: `CSWITCH_WAIT_ATTRIBUTION: NOT RUN — 0 CSwitch events captured`;
- `LOADCMAPS-ETW-AND-PATCH-RECONCILIATION-REPORT.md` §4: "trace captured ZERO CSwitch";
- `LOADCMAPS-SOURCE-REVISION-CORRECTIONS.md` §5: "field-level probe confirms CSwitch absent".

Why they were wrong:
- string grep for `OldThreadId` fails because tracerpt emitted these events as
  `<BinaryEventData>` with **no decoded field names**;
- the RenderingInfo-name pass keyed on `<Opcode>` *names*, but classic events have
  `<Provider />` empty and produce a rendered `Stack` for many;
- the bounded field probe checked **decoded field names**, which are absent by design.

Correct status: **CSwitch present (YES); wait-reason attribution PARTIAL / NOT VERIFIED**.

---

## 3. Corrected wait-state interpretation (do not invent "Execution")

Authoritative enum facts:
- `OldThreadState` (byte@14, plausible): `1=Ready`, `2=Running`, `3=Standby`,
  `5=Waiting`, etc. (state, **not** wait reason).
- `OldThreadWaitReason` (byte@12, plausible but version-sensitive): classic values
  include `0=Executive`, `2=UserRequest`, `5=ExecutionDelay`, `8=LpcReceive`,
  `9=LpcReply`, `10=VirtualMemory`, `11=PageIn`, `12=PageOut`, `15=DelayExecution`, …
  Extended codes (25/27/31/32/37) are **not safely nameable** without an authoritative
  decoder for this payload version.
- **There is no wait reason named "Execution".** Do not write one. A thread that is
  Running/Standby in a CSwitch is *not waiting on a dispatcher object*.

Distinguish, independently:
- **CPU execution**: parent thread observed Running / `ExecutionDelay` (code 5) with
  profiler samples on-CPU. CSwitch alone does not measure CPU time.
- **Ready-to-run delay**: `ReadyThread` timestamp (became runnable) → next CSwitch with
  NewThreadId=that TID; requires both events, not one.
- **Kernel waiting**: OldThreadState=Waiting + a named reason (Executive/ExecutionDelay/
  DelayExecution) — still not a specific subsystem.
- **Page-in waiting**: reason `PageIn`/`VirtualMemory` **plus** independent HardFault
  and FileIO/DiskIO correlation by timestamp, TID, FileObject.
- **IPC/LPC waits**: reason `LpcReceive`/`LpcReply` **plus** IPC marker timing; a
  wait reason alone does not identify the font-cache service.
- **Other dispatcher waits**: EventPair/Mutant/Semaphore reasons are generic; require
  stacks to attribute.

**Per-TX decoded snapshot (`analysis/cswitch-final.json`, thread-ID-level PROVEN):**

| TX | parent GM switched out / in | OldThreadState (byte14) | plausible wait reason (byte12, codes) |
|---:|---:|---|---|
| 1 | 2 / 2 | Waiting×2 | ExecutionDelay×1, Suspended×1 |
| 2 | 12 / 13 | Waiting×8, Standby×4 | Executive×3, ExecutionDelay×2, ext27/32/31/28 |
| 3 | 24 / 26 | Waiting×11, Standby×9, Ready×4 | ExecutionDelay×9, ext32×5, ext27×4, ext31×4, Executive×2 |
| 4 | 5 / 6 | Standby×3, Waiting×2 | ext32×2, ext27×2, ExecutionDelay×1 |
| 5 | 47 / 53 | Standby×31, Waiting×15, Ready×1 | ext32×24, ExecutionDelay×19, ext27/31×4 |
| 6 | 52 / 54 | Standby×25, Waiting×26, Ready×1 | ExecutionDelay×29, ext32×10, Executive×6, ext27×5, ext31×2 |

Reading (conservative): during TX3/TX4 the parent GeckoMain was repeatedly taken off
the CPU while in Waiting **or** Standby/Ready states — consistent with the
run-to-completion head-of-line (IPC task queued behind `LoadCmapsRunnable::Run()`), but
**not proof** that it was blocked on font I/O. Extended reason codes and byte13
conflict require independent decoding. FileIO/HardFault/DiskIO correlation is a
separate step; none of it is claimed here.

---

## 4. TX3/TX4 dynamic fast-path evidence matrix

Separate **A (source branch exists)**, **B (duration consistent)**, **C (runtime proves
branch taken)**:

| claim | A source | B consistent | C runtime proven | evidence |
|---|---|---|---|---|
| TX3 `aLoadCmaps=false`, sender `WhichPrefFontSupportsChar` | **YES** | — | **YES** (symbolized content stack) | `callpath-and-sample-reconciliation.md`: stack 2145, PC at gfxTextRun.cpp:4113; header default `false` gfxPlatformFontList.h:431 |
| TX3 outer guard `!IsInitialized()` can bypass work when family already initialized | **YES** (gfxPlatformFontList.cpp:3225) | handler 0.032 ms consistent | **NO** — family identity/runtime `IsInitialized` absent | markers only `{"type":"StackMarker"}` |
| TX4 `aLoadCmaps=true`, sender `SearchAllFontsForChar` | **YES** | — | **YES** (symbolized stack 2195) | SharedFontList.cpp:517 explicit `true` |
| TX4 cannot bypass outer guard (because `|| aLoadCmaps` always true) | **YES** (source logic) | handler 0.004 ms is *not* inconsistent — it enters the function then early-outs inside | **NO** — whether per-face cmaps/aggregate existed is unmeasured | source: gfxPlatformFontList.cpp:1998-1999, gfxDWriteFontList.cpp:509, SharedFontList.cpp:641 |
| TX4 inner per-face cmap skip + SetupFamilyCharMap no-op explains ~0 handler | **YES** (branches exist) | **YES** (0.004 ms) | **NO** — must NOT promote A+B to C | no face-count / cmap-state markers in archived profile |

**Minimum instrumentation to establish C** (family/face/runtime facts):
- requested `familyIndex`, `generation`, `family key/name`, `aLoadCmaps` at send/handler;
- `family->IsInitialized()` and `IsFullyInitialized()` at handler entry;
- `NumFaces()`, count of faces with `!mCharacterMap.IsNull()`, count of actual
  `ReadCMAP()` calls;
- whether `SetupFamilyCharMap` early-returned vs unioned;
- elapsed time per operation (begin/end interval).

**Does v3 already cover it?** Partially:
- v3 records `gen, idx, key, name, aLoadCmaps`, `init-begin/end`, `handler-enter/exit`,
  per-face `readcmap-begin/end/skip`, `dwrite-enum-*`, `aggregate-begin/end`, so it gives
  family identity + actual ReadCMAP/aggregate events + intervals.
- **Missing minimal fields** (one small increment, do not modify v3 yet):
  1. on `init-begin`/`handler-enter`: `facesAlready` and `facesWithCmap` (two uint32);
  2. on `init-end`: `readCmapCalls` and `aggregateDidWork` (bool/uint32);
  3. on `setup-family-charmap`: a `skip` vs `union` terminal (or reuse aggregate terminal with a value).
  These four scalar fields turn A+B into C by recording the *runtime branch decision*.
  No new heavy marker family is needed.

---

## 5. TX3/TX4 timing-boundary claim — reclassify

Prior wording "TX3/TX4 dispatched exactly at LoadCmapsRunnable boundaries" is **too strong**.
What the archived profile actually has:
- `LoadCmapsRunnable::Run()` **aggregate sample range** 1529.5934–2699.5483 ms parent
  (`cross-capture-loadcmaps.json`, 872 samples), one family per `Run()` with
  reposts (:1635/:1642) — but **no marker per individual Run invocation**.
- TX3 T4=1757.491 and TX4 T4=1872.823 fall inside that aggregate range and were
  described as "at a run boundary" in session-09; that is **sampled-stack/timestamp
  proximity**, not an exact event-recorded boundary.

Correct label: **sampled-stack evidence + timestamp proximity / inference from
aggregate loader intervals** — NOT exact Run completion evidence. Do not state exact
individual Run start/end timestamps from this profile. (A v3 build's `loadtask enter/
exit/repost` markers would provide exact boundaries.)

---

## 6. B1 preflight (no-build stock capture) — exact procedure & acceptance

Goal: determine whether TX3-like 197 ms dispatch and TX6-like 24.7 ms handler have
different OS-level execution profiles. **Do not run a cold-VM capture until preflight passes.**

1. **Verify WPRP**: confirm `scripts/FFIPC.wprp` contains
   `<Keyword Value="CSwitch" />` and `<Stack Value="CSwitch" />` under the kernel
   provider, and that the profile is referenced as `!FFIPC` (not the full Id).
2. **Disposable 3–5 s stock capture** (local warm fixture, normal user Firefox,
   elevated ETW control only): start WPR, open the local pinned page, stop WPR to a
   *new* small ETL. No BiDi/DevTools. Do not touch existing ETLs.
3. **Decode**: `tracerpt new.etl -of XML -o probe.xml`.
4. **Assert Thread/CSwitch identity** (this is the step the old analysis missed):
   grep for `<EventGuid>{3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c}</EventGuid>` events with
   `<Opcode>36</Opcode>` and a **28-byte `BinaryEventData`**. Confirm dword@0/@4 are
   plausible TIDs. Do **not** require decoded `<Data Name="OldThreadId">` — classic
   MOF providers yield raw binary here.
5. **Parent-GM assertion**: from the same capture, read parent GeckoMain TID via
   `MOZ_PROFILER_SHUTDOWN` JSON (`meta.pid`, `threads[0].tid`), then assert ≥1
   CSwitch binary event with dword@0 or dword@4 == that TID.
6. **Stack assertion**: if `<Stack>`/callchain data is present for those CSwitch
   events, record it; otherwise explicitly mark "no CSwitch stacks".
7. **Timestamp/TID attribution**: ETW header `SystemTime` and `ProcessorID` must be
   recorded per event; correlate with profiler markers only via the same session
   clock, never via per-process relative time.

**Acceptance criteria:** steps 4–6 all pass (or step 6 explicitly N/A) → proceed to a
cold-VM snapshot/revert full capture. If 4 or 5 fail → **stop and diagnose the
collector** (keyword/profile reference/MOF availability); do not produce large ETLs.
Do not claim CSwitch alone identifies DirectWrite/disk — correlate FileIO/HardFault/
DiskIO by TID + FileObject + timestamp independently.

---

## 7. Whether v3 needs more instrumentation

v3 patch lineage preserved; **do not modify it this round**. It already covers
enqueue/dispatch/run/handler/reply/family identity/DWrite cmap intervals. The minimal
*optional* increment from §4 (facesAlready/facesWithCmap/readCmapCalls/aggregateDidWork)
would be needed only if the goal is to prove the TX4 inner-fast-path was actually taken.
For the §6 OS-level B1 leaf question, **no v3 build is required** — stock CSwitch +
FileIO/HardFault + profiler timestamps suffice. Keep v3 unchanged until B1 shows
whether the remaining uncertainty is family/branch (then v3 + small increment) or
pure scheduling/kernel wait (then stock evidence may settle it).

---

## Final classification

| item | status |
|---|---|
| Opcode-36 identity (Thread/CSwitch vs FileRundown vs other) | **PROVEN** by EventGuid |
| CSwitch events present in pilot5 | **YES** (1,758,449 Thread-event-class opcode-36 events; 8,810 parent-GM switch-outs) |
| Prior "0 CSwitch / attribution NOT RUN" claims | **RETRACTED — wrong** |
| CSwitch raw payload = authoritative CSwitch schema | **PARTIAL** (TIDs plausible; byte13 conflicts; 28B vs 20/24B version mismatch) |
| Independent decoder agreement | **NOT VERIFIED / NOT RUN** (PerfView/WPA/xperf absent; TDH ERROR_NOT_FOUND) |
| Wait-reason state for TX3/TX4/TX6 | **OBSERVED as raw codes/states; semantic naming NOT VERIFIED for extended codes** |
| TX3/TX4 family identity + which scenario (same/different family) | **NOT VERIFIED** |
| TX4 inner-fast-path runtime proof | **NOT VERIFIED** (A+B only; minimum fields identified) |
| "Dispatched exactly at Run boundary" | **DOWNGRADED** to sampled/timestamp inference |
| v3 modification | **NOT DONE** (optional increment specified only) |

No push, build, GHA, Bugzilla, school access, full capture, historical-data change,
or patch change occurred. Existing reports remain; their CSwitch-absent lines are
superseded by this audit.

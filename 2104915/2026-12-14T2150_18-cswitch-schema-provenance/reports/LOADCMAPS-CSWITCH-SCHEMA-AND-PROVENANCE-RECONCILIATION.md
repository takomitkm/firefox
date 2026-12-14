# LOADCMAPS-CSWITCH-SCHEMA-AND-PROVENANCE-RECONCILIATION.md

Bug 2104915 — targeted correction of `LOADCMAPS-CSWITCH-DECODER-AND-DYNAMIC-BRANCH-AUDIT.md`.
No new capture, no build, no push, no GHA, no Bugzilla, no source/patch change.
All original ETLs/profiles/reports preserved; this is an additive correction.

---

## 1. Terminology correction (fix everywhere in the lineage)

| term | correct value in this case |
|---|---|
| **Provider identity** | Classic NT Kernel Logger. In tracerpt XML `<Provider />` is **empty** — there is no manifest provider Name/GUID attribute. The classic provider GUID as logged by ETW is `{9e814aad-3204-11d2-9a82-006008a86939}` (seen elsewhere in the same trace), but for these CSwitch rows tracerpt supplies no Provider element at all. |
| **Event class GUID** | **`{3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c}`** — this is the **Thread event class GUID**, NOT a provider GUID. The previous audit called it a "classic Thread provider GUID"; that was imprecise. |
| **Event type** | **36** = `CSwitch` in the Thread event class (`[EventType{36}, EventTypeName{"CSwitch"}]`). |
| **Event version** | **5** for all 1,758,449 Thread-class opcode-36 events examined. Microsoft/PerfView: Version 2 ⇒ EventDataLength must be 24; Version > 2 ⇒ at least 24. Our 28-byte payload is therefore **valid**, not evidence of a wrong class. |

Correction applied to: the audit report, `reconciliation-gates.json`, and the CSwitch
retraction banners in the four earlier reports (terminology updated in place; original
evidence text retained).

---

## 2. Authoritative schema and byte-13 anomaly

Sources read directly this round:
- Microsoft `https://learn.microsoft.com/en-us/windows/win32/etw/cswitch` — class
  `CSwitch : Thread_V2`, EventType 36, fields:
  `NewThreadId(u32)@0, OldThreadId(u32)@4, NewThreadPriority(s8)@8,
  OldThreadPriority(s8)@9, PreviousCState(u8)@10, SpareByte(s8)@11,
  OldThreadWaitReason(s8)@12, OldThreadWaitMode(s8)@13, OldThreadState(s8)@14,
  OldThreadWaitIdealProcessor(s8)@15, NewThreadWaitTime(u32)@16, Reserved(u32)@20`.
- PerfView `KernelTraceEventParser.cs` → `CSwitchTraceData`: identical offsets;
  `OldThreadID = GetInt32At(4)`, `NewThreadID = EventHeader.ThreadId` (fixed up from
  offset 0), `OldThreadWaitReason = GetByteAt(0xc)`, `WaitMode = GetByteAt(0xd)`,
  `OldThreadState = GetByteAt(0xe)`, `NewThreadWaitTime = GetInt32At(16)`.
  Validation: `Version == 2 ⇒ length == 24`; `Version > 2 ⇒ length >= 24`.

### Extraction integrity (all checks pass)
- Raw `<BinaryEventData>` hex is taken **verbatim** from the XML (no base64/hex
  transformation by my parser); a direct XML grep shows ordinary hex strings.
- Representative raw event (verbatim from the previous audit):
  `0000000074720000000B00002565050EE4200200CC13000008000000`.
- Applying PerfView offsets: dword@0 = `0` (NewThreadId), dword@4 = `0x7274=29300`
  (OldThreadId) → plausible thread IDs; event Version=5, EventType=36, Event Class GUID
  `{3d6fa8d1…}`, length 28B ≥ 24 → **schema-valid version**.

### Byte 13 = 101 anomaly (NOT an extraction error)
Applying the exact offsets to the full pilot5 population (8,810 parent-GM switch-outs):

| byte | field | observed | verdict |
|---|---|---|---|
| 12 | OldThreadWaitReason | 0/2/4/5/16/25/27/31/32/37 … | **MATCHES Microsoft enum** (see §4) → decoding SUPPORTED |
| 13 | OldThreadWaitMode | 44, 100, 101, 36, 37, 33 … **0/1 in 0/8,810 events** | **OUT OF RANGE** → decoding **NOT VERIFIED** |
| 14 | OldThreadState | 1/2/3/5/7 (Ready/Running/Standby/Waiting/DeferredReady) | **MATCHES Microsoft enum** → decoding SUPPORTED |

Byte 13 is **not random**: it is strongly state-dependent
(Running→44 in ~81%, Waiting→100/101 in ~53%, Standby→100/101/44 in ~60%; cross-tab in
this session's analysis). Candidate explanations (not resolved):
1. Windows 11 build uses an **undocumented/extended layout** for v5 where byte 13 is
   not WaitMode (but bytes 12/14 still align with WaitReason/State);
2. a different field occupies byte 13 in this build while WaitMode moved;
3. genuinely out-of-range values written by the kernel (unlikely for a 0/1 enum).
I did **not** move offsets to make WaitMode plausible. No usable TraceEvent/PerfView
runtime is installed locally (dotnet exists, but no TraceEvent DLL — not installed per
the no-toolchain rule); TDH returns `ERROR_NOT_FOUND` for this classic event class.

**Canonical status:** CSwitch event identity = **PROVEN**; TID extraction = **PROVEN**;
WaitReason (byte12) = **SUPPORTED**; OldThreadState (byte14) = **SUPPORTED**;
WaitMode (byte13) = **NOT VERIFIED**; extra bytes 24–27 = **unexplored/undocumented**.

---

## 3. WaitReason names — corrected (Microsoft enumeration)

The previous audit's names were **shifted/wrong**. Correct mapping (authoritative):
`0 Executive, 1 FreePage, 2 PageIn, 3 PoolAllocation, 4 DelayExecution,
5 Suspended, 6 UserRequest, 7 WrExecutive, 8 WrFreePage, 9 WrPageIn,
10 WrPoolAllocation, 11 WrDelayExecution, 12 WrSuspended, 13 WrUserRequest,
14 WrEventPair, 15 WrQueue, 16 WrLpcReceive, 17 WrLpcReply, 18 WrVirtualMemory,
19 WrPageOut, 20 WrRendezvous, 21 WrKeyedEvent, 22 WrTerminated,
23 WrProcessInSwap, 24 WrCpuRateControl, 25 WrCalloutStack, 26 WrKernel,
27 WrResource, 28 WrPushLock, 29 WrMutex, 30 WrQuantumEnd, 31 WrDispatchInt,
32 WrPreempted, 33 WrYieldExecution, 34 WrFastMutex, 35 WrGuardedMutex,
36 WrRundown, 37 MaximumWaitReason`.

Explicitly: **5 = Suspended** (NOT "ExecutionDelay"); **27 = WrResource**,
**31 = WrDispatchInt**, **32 = WrPreempted** (NOT unknown extended codes);
**37 = MaximumWaitReason** is a sentinel, not a blocking cause.

Recomputed **pilot5 parent-GeckoMain (TID 30480)** whole-capture switch-out histogram:
`Suspended 2778, WrResource 1803, WrPreempted 1042, WrDispatchInt 913,
WrPageIn 579, Executive 553, MaximumWaitReason 509, UserRequest 334,
WrLpcReply 186, WrQuantumEnd 88, WrFastMutex 15, WrPushLock 9, WrTerminated 1`.
States: `Waiting 5895, Standby 1096, Ready 913, DeferredReady 863, Running 42, Terminated 1`.

`analysis/cswitch-pilot5-corrected.json` is the canonical per-TX table; earlier
`cswitch-final.json`/`cswitch-per-tx*.json` are superseded intermediate passes and
are kept only for lineage. **Never infer DWrite, disk I/O or font-cache from a wait
reason alone** — `WrPageIn` needs independent FileIO/HardFault/DiskIO correlation;
`WrLpcReply` still does not identify the peer.

---

## 4. Capture provenance — CRITICAL correction

The previous audit's per-TX CSwitch table (TX1–TX6) was built from
`etl/dp5-parsed/firefox_events.csv`, i.e. **pilot5** (parent PID **25436**, content 11248,
ETL `etl/ffipc-pilot5.etl` → decoded `etl/dp5/trace.csv`). The TX windows in
`cswitch-final.json` are pilot5's shortened 0.714–19.202 ms intervals at absolute
`2026-12-14T09:24:55.*`.

The previous audit **also** discussed GHA cold numbers (TX3 197.4 ms, TX4 64 ms,
TX6 24.692 ms handler) in the same breath — those come from a **different capture**:
`profile-cold_live_1.json`, parent PID **8580**, `meta.startTime=1797174454615.13`,
content-clock offsets 470/718/783 ms. pilot5's `meta.startTime=1797211485947.95`
is **36,703,632 ms later**. There is no shared timebase.

### Explicit provenance table

| item | r1 | GHA cold | pilot5 |
|---|---|---|---|
| parent PID | 25476 | 8580 | **25436** |
| parent GeckoMain TID | (top-level) | 8312 | **30480** (`0x7710`) |
| profile JSON | `artifacts/firefox-wall-diagnostic/profile-runr1.json` | `.../gha-results/.../profile-cold_live_1.json` | `etl/profile-pilot5.json` |
| ETL | none (profile only) | none (profile only) | `etl/ffipc-pilot5.etl` → `etl/dp5/trace.csv` |
| TX wall times | 1 × 922.91 ms | 6 tx / 294 ms; TX3 197.4, TX6 24.7 handler | 6 tx / 0.714–19.202 ms |
| CSwitch events | none available | **none available** | **1,758,449**; parent-GM OUT 8,810 / IN 8,885 |
| thread lifetime map | profile | profile | Firefox provider events (0 ambiguous TIDs) + Process/Thread rundown; TIDs from raw CSwitch payload |

**Ruling:** the per-TX CSwitch counts are **pilot5-only**. They say **nothing** about
GHA cold TX3/TX4/TX6. All statements in the previous audit that mixed the two are
**downgraded/removed**. Any CSwitch-based claim about the 197 ms / 24.7 ms delays is
**NOT VERIFIED** — no CSwitch ETL exists for the GHA capture.

### pilot5 per-TX CSwitch (canonical, own capture only)

| TX | pilot5 window (content clock) | parent GM OUT/IN | OUT WaitReasons (correct names) | OUT States |
|---:|---|---:|---|---|
| 1 | .068253→.068967 | 2/2 | Suspended 1, UserRequest 1 | Waiting 2 |
| 2 | .075412→.078331 | 12/13 | Executive 3, WrResource 3, Suspended 2, WrPreempted 2, WrDispatchInt 1, WrPushLock 1 | Waiting 8, Standby 3, DeferredReady 1 |
| 3 | .085306→.093524 | 24/26 | Suspended 9, WrPreempted 5, WrResource 4, WrDispatchInt 4, Executive 2 | Waiting 11, Standby 5, Ready 4, DeferredReady 4 |
| 4 | .094888→.096668 | 5/6 | WrPreempted 2, WrResource 2, Suspended 1 | Standby 2, Waiting 2, DeferredReady 1 |
| 5 | .096681→.108956 | 47/53 | WrPreempted 24, Suspended 19, WrResource 2, WrDispatchInt 2 | Standby 25, Waiting 15, DeferredReady 6, Ready 1 |
| 6 | .108960→.128162 | 52/54 | Suspended 29, WrPreempted 10, Executive 6, WrResource 5, WrDispatchInt 2 | Waiting 26, Standby 11, DeferredReady 14, Ready 1 |

Timebase: all windows are **pilot5 ETW header SystemTime** (absolute FILETIME 100ns),
same clock as the CSwitch events in `dp5/trace.csv`; content-clock marker intervals
align after the single-session header correlation (constant epoch offset established
in the earlier clock-calibration work). No GHA/profiler-relative times are mixed here.

---

## 5. What CSwitch proves (A–F evidence levels)

| level | claim | pilot5 status |
|---|---|---|
| A | thread was switched out | **PROVEN** (old_tid=30480 in raw payload) |
| B | OldThreadState indicates Waiting/Ready/Standby/… | **SUPPORTED** (byte14 matches Microsoft enum) |
| C | a reliable wait reason is known | **SUPPORTED for byte12** with exact Microsoft names; **WaitMode NOT VERIFIED** |
| D | a wait duration can be bounded | **NOT DONE** — requires pairing OUT→IN (handle CPU migration) and/or ReadyThread→IN; counts alone are not durations |
| E | wait attributed to an OS subsystem | **NOT VERIFIED** — needs FileIO/HardFault/DiskIO + stack correlation; a reason code is generic |
| F | subsystem proven responsible for `LoadCmapsRunnable` latency | **NOT VERIFIED** in GHA (no matching ETL); pilot5 is warm/≤19 ms so not the slow case |

For CPU execution time: pair each `OUT(old=GM)` with next `IN(new=GM)`, accounting for
`ProcessorID` migration. For ready latency: `ReadyThread(TThreadId=GM)` → next `IN`.
Neither calculation is performed here; do not equate a switch count with time.

---

## 6. Final decisions

1. **Is pilot5 usable for future CSwitch analysis?** **YES, with caveats** — event identity
   and TIDs are solid; WaitReason/State supported; WaitMode not verifiable; 28B v5 payload
   is schema-valid but has an undocumented byte-13 layout and 4 extra bytes.
2. **Are its wait-reason fields reliable enough?** byte12 = **yes** (with correct names);
   byte13 WaitMode = **no (NOT VERIFIED)**; extra bytes = unexplored.
3. **Does it provide evidence about GHA cold TX3/TX4/TX6?** **NO** — different capture,
   PID, timebase, and ETL. Any such attribution is retracted.
4. **Is a new matched cold ETL capture necessary?** **YES**, if the goal is to prove OS-level
   leaf attribution (disk/page-in/DWrite-lock/CPU) for the **197 ms / 24.7 ms** GHA delays —
   no stock ETL exists for that capture. It must be B1 with the preflight assertions from
   the earlier audit (now corrected: assert Thread **event class** GUID + opcode 36, not
   "provider GUID").
5. **Does the next step require v3?** **Not for the OS-level leaf** — a stock cold ETL with
   CSwitch+FileIO+HardFault+DiskIO settles disk vs page-in vs CPU vs generic wait. v3 is
   only needed later for family identity and exact `LoadCmapsRunnable` Run boundaries, and
   its value is unchanged by this provenance correction. Remote diagnostic branch remains
   v2 (`0241e808`) with its compile error; no push/build this round.

Stop conditions honored: no push, build, GHA dispatch, Bugzilla edit, school access, new
full-size capture, or change to original ETLs/profiles/patches. v2/v3 lineage intact.

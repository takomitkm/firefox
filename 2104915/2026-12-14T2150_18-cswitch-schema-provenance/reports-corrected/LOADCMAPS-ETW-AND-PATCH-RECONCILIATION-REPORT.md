# LOADCMAPS-ETW-AND-PATCH-RECONCILIATION-REPORT.md

Bug 2104915 — ETW evidence closure + remote diagnostic patch reconciliation.
Companion to `LOADCMAPS-STOCK-RELEASE-ETW-CAPTURE-REPORT.md` (which this report
**corrects** on three points, listed at the end). No `mach build`, no GitHub
Actions dispatch, no school-machine access, no Bugzilla edit, no push. Original
ETL/profile JSON/decoded CSVs untouched (new outputs written to fresh dirs).

> **⚠ CSWITCH CLAIM RETRACTED (2026-12-14 decoder audit).** The §4 "trace captured ZERO
> CSwitch → NOT RUN" statement (and the identical gate line) was WRONG: the CSwitch
> events are present but were emitted by tracerpt as undecoded `BinaryEventData`
> (classic Thread MOF provider `{3d6fa8d1…}`, header opcode 36). Identity and
> parent-GM switch counts are PROVEN; fine-grained wait-reason naming is PARTIAL /
> NOT VERIFIED. See `LOADCMAPS-CSWITCH-DECODER-AND-DYNAMIC-BRANCH-AUDIT.md`. The
> original §4 text is retained for lineage but superseded.

> **⚠ SUPERSEDED IN PART by `LOADCMAPS-EVIDENCE-RECONCILIATION-AND-EXPERIMENT-DESIGN.md`
> (same date, this reconciliation round).** That later document is the authoritative
> reconciliation of Bugzilla Comment #5, the numeric-provenance table (16/9/38/19), the
> four-layer evidence decomposition, the cold×BiDi experiment design, the v3 marker-coverage
> audit, and the final judgement. Where §6 below says "GHA cold 294 ms = parent JS compile,
> 0 font frames in windows", that was the superseded unaligned-clock path-b read; the
> clock-corrected session-09 (`fontipc-loadcmaps-investigation`) shows
> 196/196 parent samples inside the TX3 dispatch delay are inside `LoadCmapsRunnable::Run()`,
> 96.2% across 9 captures. §6's tiered conclusions below are therefore **out of date** —
> use the newer document. The §1–§5 factual findings of this report (feature gate,
> rich-IPCMarker absence in ETW, FileObject→FileRundown mapping, CSwitch=0, clock
> calibration, remote-v2 blob consistency, v3 patch audit) all still stand.

## Gate summary (final)

| Gate | Result |
|---|---|
| ETW IPCMARKER (rich payload in ETW) | **NOT VERIFIED** (absent in both traces) |
| POSITIVE / NEGATIVE feature gate | **PASS** (negctl is a valid negative control — see §1) |
| FONT FILE HARDFAULT MAPPING | **PROVEN** (9 parent font-data faults resolved via FileObject→FileRundown) |
| CSWITCH WAIT ATTRIBUTION | ~~NOT RUN (0 CSwitch)~~ **RETRACTED**: CSwitch PRESENT (identity PROVEN, wait-reason semantics PARTIAL/NOT VERIFIED — see decoder audit) |
| REMOTE PATCH CONSISTENCY | **PASS for remote v2** (blobs match metadata) — but v2 has a compile error |
| SOURCE AUDIT | **PASS** |
| C++ COMPILE | **NOT RUN** |
| GITHUB ACTIONS | **NOT RUN** |

Machine-readable copy: `reports/reconciliation-gates.json`.

## 1. IPCMessages positive/negative control — corrected

Exact-REV `tools/profiler/core/platform.cpp` (rev `935724ec422`, fetched to
`evidence/REV_tools_profiler_core_platform.cpp`), startup-feature order:

1. `features = DefaultFeatures() & AvailableFeatures()` (line 6266).
2. If `MOZ_PROFILER_STARTUP` set (6322): `features |= StartupExtraDefaultFeatures()
   & AvailableFeatures()` (6408) — that adds `FileIOAll | IPCMessages` (475–479).
3. **Else-if chain (6411–6437):** if `MOZ_PROFILER_STARTUP_FEATURES_BITFIELD` is set,
   `features = strtol(...)` (6414, **assignment**). Otherwise if
   `MOZ_PROFILER_STARTUP_FEATURES` is set, `features =
   ParseFeaturesFromStringArray(..., aIsStartup=true)` (6431, **assignment**, NOT `|=`).
4. Children: `GetProfilerEnvVarsForChildProcess` (6769–6776) writes the *active*
   `ActivePS::Features()` into `MOZ_PROFILER_STARTUP_FEATURES_BITFIELD`, so a child
   takes step 3-bitfield and inherits the parent's exact set.

So the explicit `MOZ_PROFILER_STARTUP_FEATURES` string **overrides** the auto-added
`StartupExtraDefaultFeatures()`; `ipcmessages` is re-added only if the literal token
`default` appears (6424–6435 + `ParseFeature` 5818–5820), which it does not.

Reconciling the two profiles (`etl/profile-*.json` → `meta.configuration.features`):

| run | parent features | a child's features |
|---|---|---|
| pilot5 | seqstyle, stackwalk, **ipcmessages**, processcpu | seqstyle, stackwalk, **ipcmessages**, processcpu |
| negctl | seqstyle, stackwalk, processcpu | seqstyle, stackwalk, processcpu |

**negctl is a VALID negative control** — `ipcmessages` is genuinely absent at parent
and every content process, with no other feature injection (no `default`, no
`..._BITFIELD` from outside). The prior report's "negative-control invalid /
auto-enabled" claim was **wrong** and is corrected here.

## 2. Rich IPCMarker TraceLogging payload — NOT emitted in ETW

Both content processes (pilot5 pid 11248; negctl pid 33168) carry exactly **12
`PContent::Msg_InitializeFamily` IPDL StackMarker events** (6 phase-2 + 6 phase-3).
These are `Task`/`MarkerName`-named, `ETWStoreName`, and are **feature-independent**
(present in negctl too). They are NOT `IPCMarker`.

I enumerated every distinct TraceLogging event *shape* (payload field-set) for the
provider across the whole pilot5 trace (1,010,282 events) and negctl trace (347,842
events) — `scripts/schema_inventory.py`, output `etl/dp5-parsed/ffx-schema-*.csv`.
26 shapes in pilot5, 27 in negctl. **No shape contains** `otherPid`, `messageSeqno`,
`messageType`, `direction`, or `side`. A case-insensitive whole-trace field scan
(`scripts/ipc_field_variants.py`) returns: `phase` = 443032 (that is the *base* marker
field, present on every marker), `sync` = 927 (on the `(name, sync)` shape = the
JSActor Send/ReceiveMessage marker, not IPCMarker), and **zero** otherPid/
messageSeqno/messageType/side/direction.

This is a genuine absence, not a TDH decoder blind spot: TDH *did* decode 40+ other
Firefox TraceLogging field-sets in the same file (`prefKind/prefName/prefValue`,
`url/channelId`, `elementsTraversed/stylesReused`, `latency/eventType`, `name/sync`,
`After/Before` …). The exact-REV `IPCMarker` schema (`evidence/REV_ipc_glue_
MessageChannel.h:771–791`) declares payload fields `otherPid, messageSeqno,
messageType, side, direction, phase, sync, threadId`; had any such event reached the
ETW stream, tracerpt would have surfaced those fields as it did the others.

Contrast: the **same** pilot5 profiler JSON contains **8,599 rich `IPC` markers on the
parent** plus thousands per content process, each with real `otherPid`/`messageSeqno`/
`side`/`direction`/`sync` payloads (verified by decoding `markers.schema`/`data` against
`stringTable`). So the feature was active and produced markers in the JSON buffer;
they simply did not appear as rich-payload events in this WPR/ETW decode.

**Conclusion:** ETW rich-IPCMarker payload = **NOT VERIFIED** (absent). The
`ipcmessages` feature gate is established from source + profiler JSON, not from a
distinguishing ETW event. T2/T4/T8 dispatch micro-timeline cannot be reconstructed
from stock ETW.

## 3. HardFault FileObject → font path — PROVEN

Method (Section 3.1–3.3), `scripts/map_fileobjects.py`, output
`reports/hardfault-fileobject-mapping.csv`:

- **Thread identity:** `tid → pid` built from the Firefox-provider events (0
  ambiguous TIDs across the trace). Kernel HardFault header PID is the invalid
  `4294967295` sentinel; the faulting thread comes only from payload `TThreadId`.
  `0x7710 == 30480 ==` parent GeckoMain.
- **FileObject lifetime:** `FileObject → FileName` via **FileRundown** events (the
  capture-time section/image rundown; 52,302 distinct FileObjects) — this is the
  link the prior pass lacked (it only had Create.OpenPath). 64-bit hex preserved.
- **Result:** of 552 distinct HardFault FileObjects, **551 resolve via FileRundown**;
  0 via Create. (The fonts were mapped *before* capture start, so no live Create
  event exists — only the rundown names them. This is exactly the Create∩HardFault
  overlap = 0 the prior report left "not decoded".)

Per-TX parent (pid 25436 / TID 30480) in-window faults, resolved to real files:

| TX | font-data faults (`.ttf`) | code-image fault |
|---|---|---|
| 1 | — | — |
| 2 | consolai.ttf, consolaz.ttf | — |
| 3 | segoeuil.ttf, segoeuisl.ttf | DWrite.dll |
| 4 | — | — |
| 5 | — | — |
| 6 | calibrili.ttf, calibri.ttf, calibrii.ttf, calibriz.ttf, seguisym.ttf | — |

Classification:
- **HARDFAULT_ON_FONT_FILE: PROVEN** — 9 parent file-backed hard faults inside the
  sync-IPC windows, on `\Windows\Fonts\*.ttf`. (Prior report: "highly consistent but
  not individually proven" — now proven by object identity.)
- **HARDFAULT_ON_OTHER_FILE: PROVEN** — 1 parent fault on `DWrite.dll` (code page,
  not font data); 31 child-process faults also resolve (excluded from the parent claim).
- **FONT_FILE_OPEN_ONLY: FOUND** — 1,423 font Create/Open events trace-wide.
- **FONT_FILE_READ:** 26 font-path Read/Write events near the block, **but completion
  durations are NOT linkable**: kernel stores the IRP under `Irp` on Read/Write and
  `IrpPtr` on OperationEnd; measured `Read.Irp ∩ OperationEnd.IrpPtr = 0`. Durations
  left blank in `reports/fileio-readwrite-per-tx.csv`; we do NOT claim a disk-read
  completion time. FileIo Create is an *open*, not a disk read.

## 4. CSwitch / ReadyThread — NOT RUN

The trace captured **ReadyThread (917,564 events) but ZERO CSwitch events** —
confirmed three ways: whole-file string count (`OldThreadId`=0), the
RenderingInfo-keyed full pass (`scripts/kernel_full2.py`, `cswitch present: False`),
and the opcode inventory. So there is no `OldThreadWaitReason`/`WaitMode` data.

ReadyThread only proves a thread *became runnable*; it cannot establish a wait reason.
Parent-GeckoMain ReadyThread counts per TX (content GM in parens):
tx1=2(3) tx2=10(3) tx3=16(4) tx4=3(3) tx5=21(3) tx6=40(3)
(`reports/cswitch-readythread-per-tx.csv`). No DirectWrite internal-lock or FontCache
ALPC wait is claimed — **CSWITCH WAIT ATTRIBUTION: NOT RUN**. A re-capture with the
CSwitch/ThreadDispatch keyword (or a profiler build) is required for wait-reason.

## 5. Clock / transaction-boundary reconciliation

For the content-clock transactions (Section 5), `scripts/clock_calib.py`:

- **ETW header SystemTime** (FILETIME, 100 ns, absolute) vs the **same event's
  TraceLogging payload StartTime/EndTime** (QPC, 100 ns, per-process epoch) differ by
  a **constant** offset `134414993345661325` ticks; per-marker drift ≤ 9 ticks
  (0.9 µs) across the whole 6-TX block; header duration vs payload duration agree to
  ≤ 0.002 ms. → one clock, shifted epoch; conversion is exact.
- **Profiler JSON** `meta.startTimeAsQueryPerformanceCounterValue` shares that QPC
  tick epoch, so profiler-relative times convert with the same formula.
- **Cross-process:** all 12 InitializeFamily markers are on the **content** pid (the
  child issues the sync call; the parent has none). Parent↔content correlation uses
  the **single ETW-session header SystemTime**, never per-process profiler timestamps.
  The transaction table keeps TX id, marker type, pid/tid, time window, and message
  type where present; **no seqno is fabricated** (StackMarkers carry none; only the
  absent rich IPCMarker would).

## 6. Root-cause tiered conclusions

**Proven (direct evidence):**
- Stock FF162 registers + emits to the provider; a single ETL carries IPDL
  InitializeFamily markers + kernel FileIO/HardFault/ReadyThread (prior report §1–3).
- During the child's synchronous wait in the **warm pilot5** run, the **parent** GeckoMain
  thread opens Windows font files and takes **9 file-backed hard faults on specific
  `.ttf` files** (Section 3, object-resolved). This is evidence layers 1–3 (mapping +
  faults + window overlap); it does **not** prove the faults caused a stall, and this run
  was ≤19.2 ms anyway. Do **not** read "falsifies JS compilation" from it: pilot5 was a
  different, warm, no-BiDi run than r1. (Full layer decomposition and the corrected root
  cause, incl. the clock-corrected GHA `LoadCmapsRunnable` head-of-line, are in
  `LOADCMAPS-EVIDENCE-RECONCILIATION-AND-EXPERIMENT-DESIGN.md` §0/§2/§3.)
- ETW header↔payload clock is a constant-offset (no skew) mapping (Section 5).

**High-confidence inference (state residuals):**
- Parent font-file I/O during the sync IPC is the cause of the wait. Evidence: TX2/3/6
  font opens + font-data faults co-timed to the child's wait windows; OS-warm caps it
  at 19 ms vs GHA cold 197 ms. Residual alternatives NOT excluded: page-in from the
  OS file cache (not disk) could be cheap; the wait could still include lock/scheduler
  time (CSwitch NOT RUN) or FontCache-service round-trips (no such provider on host).
- The work is DirectWrite cmap/face construction (consistent with LoadCmapsRunnable),
  but **not proven** to be `LoadCmapsRunnable::Run()` specifically vs the synchronous
  `RecvInitializeFamily` handler — the ETW lacks the seqno/family identity that would
  separate them (that is the patch's job).

**Not proven:**
- Whether page faults dominate wall-clock (no CSwitch timing; no per-fault service time).
- Exact family index/generation and same-family-vs-different-family (needs patched build).
- DirectWrite-internal split (file I/O vs page fault vs lock vs service IPC vs CPU).
- OS-cold replication (this host is warm).

## 7. Remote diagnostic patch — verified + v3 fix prepared (not pushed)

Re-read remote `diagnostic/fontinit-loadcmaps` (HEAD re-verified
`0241e808a0805ba69659254d9fcd98b7249cb0a6`). Applied remote
`diagnostic/fontinit-diagnostic.patch` (bytes = local v2 `fa8640ee…`, 49,498 B)
to `patch-tree/orig` → produced blobs match the remote
`DIAGNOSTIC-PATCH-METADATA.json` `patched_blob` for **all 8 files**:
`194696a8 / 63df49c3 / 8aa41657 / 9ea4e804 / 7db1f253 / ee6a4445 / 794903dd /
43e5a4dc`. Workflow `DIAG_BASE_COMMIT=935724ec…` matches metadata base.
→ **REMOTE v2 CONSISTENCY: PASS.**

**But remote v2 has a deterministic compile error** the CI's
`verify_revision.py` (a sha/blob checker) cannot catch:
`gfx/thebes/FontInitDiagnostics.h` `MarkerTaskEvent` references undeclared
`aStartIndex` (params are `aIndex`). Building this branch fails.

**Three divergent patch lineages reconciled** (the prior report conflated these):

| tree | sha256 | P0 RAII seqno | channelHash | aStartIndex compile bug | dup publish-end | create-face fail-term | task-post/run chan | on remote? |
|---|---|---|---|---|---|---|---|---|
| `mod` | `397c9376` (44,286 B) | yes | **no** | no | no | yes (faceCreated) | no | **no** |
| `v2` | `fa8640ee` (49,498 B) | yes | yes | **YES (compile fail)** | **yes** | **no (success-only)** | **no** | **YES** (`diagnostic/fontinit-loadcmaps`) |
| `v3` | `1055ae9f` (50,053 B) | yes | yes | no | no (init-publish) | yes (HRESULT terminal) | yes | not pushed |

Note the non-monotonic history: `mod` (397c9376) already had the always-paired
create-face but **no channelHash**; `v2` added channelHash but **regressed** both the
create-face pairing (success-only) and the publish naming, and introduced the
aStartIndex compile error. `v3` restores/keeps every good property.

The prior ETW report §6 cited `397c9376` (the `mod` tree) as "the patch", but the
remote branch actually carries `fa8640ee` (`v2`) — a *different* lineage that added
`channelHash` yet re-introduced the compile error and left the 7.2/7.3/7.4 gaps.
`v3` is branched from the **remote** `v2` (the branch of record) and fixes all four
audit items, so `v3` supersedes both. `workflow/DIAGNOSTIC-PATCH-METADATA.v3.json`
records `supersedes_patch_sha256 = fa8640ee` with the new per-file `patched_blob`
(the 4 changed files), matching `verify_revision.py`'s blob checks.

**v3 prepared** (`patch/fontinit-diagnostic.v3.patch`, sha256 `1055ae9f6ccec938…`,
40 hunks, 50,053 B; round-trip verified "REPRODUCES V3 TREE"; `git apply --check
--whitespace=error` clean; concat-aware fmt/arg audit 0 mismatches; braces/parens
balanced). It fixes, on top of v2:
- **7.1** `aStartIndex`→`aIndex` (compile fix); corrected the channelHash comment
  (64-bit `LossyNarrowChannelId` xor-fold, not "32-bit narrowing"; documented the
  birthday-bound collision + no systematic-collision structure); removed the stale
  `diagIpcId()` reference.
- **7.2** outer `gfxPlatformFontList::InitializeFamily` `publish-end` → renamed
  `init-publish`; `SharedFontList::AddFaces` keeps the sole publish-begin/end owner.
- **7.3** `create-face-end` now emitted on `CreateFontFace` **failure** too
  (v1=0, v2=HRESULT); the HRESULT is captured before the `SUCCEEDED()` branch,
  production control flow unchanged. (Coverage caveat: the SEH `MOZ_SEH_EXCEPT`
  around the face loop still cannot emit a marker from inside the handler — a hard
  SEH unwind past the begin is not guaranteed to pair; documented, not claimed full.)
- **7.4** `ipc task-post` / `ipc task-run` now carry `chan=LossyNarrowChannelId(...)`
  so `recv → task-post → task-run → dispatch → handler → reply` all join on
  `(seqno, channelHash)`; the read is inside `MonitorAutoLock`, matching the
  `mMessageChannelId MOZ_GUARDED_BY(*mMonitor)` contract.

Blob delta v2→v3: **4 files change** (FontInitDiagnostics.h, gfxPlatformFontList.cpp,
gfxDWriteFontList.cpp, MessageChannel.cpp); moz.build, SharedFontList.cpp,
ContentParent.cpp, MessageChannel.h unchanged. New patched blobs:
`ef5604cb / 2f35877c / 0f3b90cd / 0bebd114` (v3) — recorded in
`workflow/DIAGNOSTIC-PATCH-METADATA.v3.json` (with `supersedes_patch_sha256`).
**Not pushed** (per Section 8 stop conditions); push+CI decision is the user's.

## Corrections to the prior report

`LOADCMAPS-STOCK-RELEASE-ETW-CAPTURE-REPORT.md` had three claims this session
overturns; I have amended them in place and kept a note pointing here:
1. "negative-control invalid / auto-enabled ipcmessages" → **negctl is a valid
   negative** (§1).
2. "12 InitializeFamily StackMarker ⇒ provider path works / treated near-rich" →
   StackMarkers are feature-independent IPDL; **no rich IPCMarker payload is in
   either ETL** (§2).
3. "HardFault FileObject→font-path mapping was not decoded" → now **proven** via
   FileRundown (§3).

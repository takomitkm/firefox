# LOADCMAPS-STOCK-RELEASE-ETW-CAPTURE-REPORT.md

Stock Firefox 162 Release ETW capture + diagnostic patch audit for Bug 2104915.
All work in `S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/`; inputs inventoried/hashed
(`evidence/input-evidence-manifest.json` from the previous workspace). No production
Firefox source, Bugzilla, or pre-existing evidence was modified. No optimization made.

> **⚠ AMENDED 2026-12-14 (ETW evidence closure + patch reconciliation session).**
> Three claims below were overturned by follow-up analysis; see
> **`LOADCMAPS-ETW-AND-PATCH-RECONCILIATION-REPORT.md`** for full detail.
> 1. **negctl IS a valid negative control.** The `MOZ_PROFILER_STARTUP_FEATURES`
>    string path *assigns* `features =` (platform.cpp:6431), overriding the
>    `StartupExtraDefaultFeatures()` OR'd at 6408; negctl metadata lacks
>    `ipcmessages` at parent and every child. The "auto-enabled / negative control
>    invalid" line is WRONG.
> 2. **The 12 InitializeFamily ETW events are IPDL StackMarkers, NOT rich
>    IPCMarkers.** No event in either ETL carries `otherPid/messageSeqno/messageType/
>    side/direction`; TDH decoded 40+ other TraceLogging field-sets, so the absence is
>    real. Rich IPCMarker ETW payload = **NOT VERIFIED** (it IS in the profiler JSON:
>    8,599 parent IPC markers).
> 3. **HardFault FileObject→font-path is now PROVEN** (via FileRundown rundown, the
>    link this pass lacked): 9 parent font-data faults in-window (tx2 Consolas, tx3
>    Segoe+DWrite.dll-code, tx6 Calibri). ~~CSwitch = 0 events captured → NOT RUN~~
>    **RETRACTED 2026-12-14 decoder audit**: CSwitch events ARE present (Thread GUID
>    `{3d6fa8d1…}` opcode 36, emitted as undecoded BinaryEventData); see
>    `LOADCMAPS-CSWITCH-DECODER-AND-DYNAMIC-BRANCH-AUDIT.md`.

## Gate summary

- **PROVIDER REGISTERED: PASS** — `Mozilla.FirefoxTraceLogger` GUID `{c923f508-96e4-5515-e32c-7539d1b10504}` events in ETL (pilot4 decoded 414,124 events; pilot5 Firefox-provider events for my PIDs 58,075).
- **PROVIDER ENABLED: PASS** — WPR session with keyword `0x1` / level 5; `IPCMarker` (Generic group, bit 0x1) emitted into ETL.
- **IPCMESSAGES ACTIVE: PASS for `pilot5`; NEGATIVE-CONTROL CAVEAT.** `MOZ_PROFILER_STARTUP_FEATURES=ipcmessages,...` was requested and the profiler dump reported the feature set. Source says `MOZ_PROFILER_STARTUP` auto-enables IPCMessages anyway; so the negative control did NOT truly disable it. Both `pilot5` and `negctl` decoded traces contain **12** `PContent::Msg_InitializeFamily` **StackMarker** events (those are IPDL-generated and feature-independent). Therefore: (a) StackMarkers in ETL do **not** prove the `ipcmessages` feature gate; (b) no observed event in either trace carried the rich `IPCMarker` payload fields (`MessageSeqno`, `MessageType`, `OtherPid`, `Direction`, `Side`, `Sync`), so this capture did not positively demonstrate the rich IPC payload path end-to-end. Feature activation is established from configuration/source, not from a distinguishing ETW event.
- **IPC EVENTS IN ETL: PASS** — 12 `Msg_InitializeFamily` markers (6 phase-2 starts + 6 phase-3 ends) for my content PID 11248; ETW payload `StartTime/EndTime` are 100 ns ticks (÷10000 = ms) and match the profiler-dump intervals **exactly**.
- **KERNEL EVENTS IN ETL: PASS** — decoded kernel events include `Create/Read/Close` FileIo with `OpenPath`, `HardFault` (3,029), `ReadyThread` (917,564), `VirtualAlloc` (127,119). **CORRECTION 2026-12-14 decoder audit (supersedes the earlier "CSwitch absent" correction):** CSwitch events were **present but undecoded** by tracerpt (classic Thread MOF provider `{3d6fa8d1…}` header opcode 36, emitted as `<BinaryEventData>`); identity and parent-GM switch counts are now PROVEN, fine-grained wait-reason semantics remain NOT VERIFIED. See `LOADCMAPS-CSWITCH-DECODER-AND-DYNAMIC-BRANCH-AUDIT.md`. The earlier "0 CSwitch" and "grep found CSwitch" readings were both method errors.
- **CLOCK CORRELATION: PASS (within one clock)** — ETW `SystemTime` span per transaction matches ETW payload `Start/End` ticks and the profiler dump durations to 0.001 ms. Cross-process raw marker times remain only comparable via `otherPid + seqno`, not absolute wall time.
- **FONT FILE I/O EVIDENCE: FOUND** — parent GeckoMain (PID 25436 / TID 30480) opens `C:\Windows\Fonts\*.ttf` files with `Create` events **inside** the IPC wait windows (tx2: ConsolasI/Z; tx3: 9 Segoe UI variants; tx4: ArialBI/ARIBLK/Bahnschrift; tx5: 29 Bahnschrift opens; tx6: 13 Calibri variants).
- **PAGE FAULT EVIDENCE: FOUND** — parent GeckoMain has `HardFault` events inside tx2 (2), tx3 (3), tx6 (5), with `ByteCount` 16–64 KB and file-backed `FileObject` + `ReadOffset`; 19 such faults within ±100 ms of the transaction block. These are consistent with mapped font-file pages, though the FileObject→font-path mapping was not decoded.
- **THREAD WAIT EVIDENCE: INCONCLUSIVE** — `ReadyThread` events for parent/content threads occur in windows (parent 2/10/16/3/21/40, content 3/3/4/3/3/3 per tx), but without `CSwitch` parse + wait-reason/ALPC data this does not establish a specific lock or FontCache wait.

## 1. Exact-REV IPCMarker → ETW implementation evidence

Sources fetched at pinned revision `37cde210054934bf909a7b6bb83a4c3e51441d0f` into `evidence/REV_*` (hashes recorded in the workspace manifest):
- `tools/profiler/core/ETWTools.cpp:23–30` — `TRACELOGGING_DEFINE_PROVIDER(kFirefoxTraceLoggingProvider, "Mozilla.FirefoxTraceLogger", {c923f508,…,0504})`; `ETW::Init()` at `:49–51` calls `TraceLoggingRegisterEx`. `ETWEnableCallback` sets `gETWCollectionMask = aMatchAnyKeyword` (`:35–47`).
- `tools/profiler/public/ETWTools.h:42–45` — `IsProfilingGroup(group) = gETWCollectionMask & uint64_t(group)`; `:326–370` `EmitETWMarker` emits only if `IsProfilingGroup(MarkerType::Group)`, using `_tlgWriteTransfer`.
- `mozglue/baseprofiler/public/BaseProfilerMarkersPrerequisites.h:896–903` — `enum class ETWMarkerGroup : uint64_t { Generic = 1, … }`. So session keyword must include bit `0x1` for Generic.
- `tools/profiler/core/platform.cpp:6247` — `profiler_init()` calls `ETW::Init()` (before `MOZ_PROFILER_HELP` handling at `:6254`); `:475–479` `StartupExtraDefaultFeatures()` includes `ProfilerFeature::IPCMessages` and `FileIOAll` when `MOZ_PROFILER_STARTUP` is set; `:6408` applies `StartupExtraDefaultFeatures() & AvailableFeatures()`; `:6424–6435` `MOZ_PROFILER_STARTUP_FEATURES` string overrides after that; `:6769–6776` propagates the active feature bitfield to child processes via `MOZ_PROFILER_STARTUP_FEATURES_BITFIELD`.
- `tools/profiler/public/ProfilerState.h:48/85` — feature string `"ipcmessages"` maps to `ProfilerFeature::IPCMessages`; `:315–320` `IsCollectingMarkers()` is true if profiler active OR `ETWCollectionEnabled` OR Perfetto.
- `tools/profiler/public/ProfilerMarkers.h:153–160` — `profiler_add_marker_impl` calls `ETW::EmitETWMarker(...)` unconditionally before the profiler buffer path.
- `ipc/glue/MessageChannel.cpp:2332` (pinned corpus) — `AddProfilerMarker` creates the IPC marker only `if (profiler_feature_active(ProfilerFeature::IPCMessages))`; the rich IPC fields are passed as `IPCMarker` payload; `ipc/glue/MessageChannel.h:~772–810` `IPCMarker` sets `Group = ETWMarkerGroup::Generic`, payload fields include otherPid/seqno/messageType/side/direction/phase/sync/originThreadId.
- Release 162 includes this path: `xul.dll` strings + the actual ETW events observed confirm it in the shipped binary.

Net: **starting an ETW provider alone is insufficient** — the process must have `IPCMessages` active (automatically under `MOZ_PROFILER_STARTUP`, or explicitly via `MOZ_PROFILER_STARTUP_FEATURES=ipcmessages`) for `Msg_InitializeFamily` IPC markers to be generated; and the session keyword must include Generic `0x1`.

## 2. Provider registration / enablement / feature gate

WPR custom profile `scripts/FFIPC.wprp` (copy at `C:\Windows\Temp\ffipc\FFIPC.wprp`) combines:
- `SystemProvider` keywords: ProcessThread, CSwitch, ReadyThread, SampledProfile, FileIO, FileIOInit, DiskIO, HardFaults, VAMap, VirtualAllocation, Loader (stacks: SampledProfile/CSwitch/ReadyThread/FileCreate/FileRead/FileClose/PagefaultHard).
- `EventProvider` `c923f508-96e4-5515-e32c-7539d1b10504`, Level 5, Keyword `0x1` (Generic) → Firefox IPC markers.
- `EventProvider` `Microsoft-Windows-Win32k`, keyword `0x100000000` (Fonts) — no DirectWrite provider exists on this host (enumerated; see `analysis/wpr-etw-feasibility.md`).

Capture command model (run via `scripts/capture_etw.py`; Firefox always launched as the Medium-IL `takomi` user, only ETW control elevated via `gsudo <bat>`):
```bat
wpr -start "C:\Windows\Temp\ffipc\FFIPC.wprp!FFIPC" -filemode
set MOZ_PROFILER_STARTUP=1& set MOZ_PROFILER_STARTUP_FEATURES=ipcmessages,stackwalk,processcpu,seqstyle
firefox --headless --new-instance --no-remote --profile <fresh> --screenshot <shot> --window-size=1280,942 http://127.0.0.1:<port>/live-contributors-2026-12-13.html
wpr -stop C:\Windows\Temp\ffipc\ffipc-<tag>.etl "FFIPC <tag>" -compress -force
```
No WebDriver/BiDi/CDP/DevTools and no DOM/geometry/computed-style probes. The live page's own JS is page behavior, not harness instrumentation.

## 3. Actual captures / files / hashes

| Capture | ETL path | Bytes | SHA-256 | Profiler dump | Notes |
|---|---|---:|---|---|---|
| pilot5 (positive) | `etl/ffipc-pilot5.etl` (copy of `C:\Windows\Temp\ffipc\ffipc-pilot5.etl`) | 261,219,962 | `38b9b8abcd13a7bfd90bfc6e03ddc382f286d5f94d771f62bd5ea416583b7ccf` | `etl/profile-pilot5.json` (23.4 MB, complete, rc=0) | parent PID **25436** (GeckoMain TID **30480**), content PID **11248** (TID 28740); 6 IPC transactions. |
| negctl (negative) | `etl/ffipc-negctl.etl` | 136,371,946 | `7d50488ae88189beb716ba661428eb52b253b57b236bb1e8991938a045a5f0a9` | `etl/profile-negctl.json` (rc=0) | `MOZ_PROFILER_STARTUP_FEATURES` without `ipcmessages`; profiler meta `[seqstyle,stackwalk,processcpu]`. |

Raw ETL left in `C:\Windows\Temp\ffipc\` (original, never overwritten). Decoded CSV/XML in `etl/dp5/` (~10.3 GB) and compact extracts in `etl/dp5-parsed/`. All analysis scripts in `scripts/`.

## 4. IPC transaction timeline (from pilot5 ETW + profiler dump, 100 ns ticks)

| TX | ETW SystemTime (content clock) | Payload start→end (ticks) | Duration ms | Content PID/TID |
|---:|---|---:|---:|---|
| 1 | 09:24:55.068253 → .068967 | 1858205021211→1858205028352 | 0.714 | 11248/28740 |
| 2 | 09:24:55.075412 → .078331 | 1858205092786→1858205121995 | 2.921 | 11248/28740 |
| 3 | 09:24:55.085306 → .093524 | 1858205191739→1858205273918 | 8.218 | 11248/28740 |
| 4 | 09:24:55.094888 → .096668 | 1858205287555→1858205305361 | 1.780 | 11248/28740 |
| 5 | 09:24:55.096681 → .108956 | 1858205305487→1858205428243 | 12.275 | 11248/28740 |
| 6 | 09:24:55.108960 → .128162 | 1858205428285→1858205620307 | 19.202 | 11248/28740 |

These durations match the profiler-dump intervals `[0.714, 2.921, 8.218, 1.781, 12.276, 19.202]` ms exactly (raw ticks ÷10000). The decoded ETW payload carries only StackMarker base fields (`MarkerName`, StartTime, EndTime, Phase, CategoryPair, flow) — **no `messageSeqno`, otherPid, direction, side, sync** — in both the positive and negative runs. The negative control (`MOZ_PROFILER_STARTUP_FEATURES` without `ipcmessages`, though `MOZ_PROFILER_STARTUP` auto-enables it) also produced 12 identical StackMarkers, confirming they are feature-independent IPDL markers. Therefore **T2/T4/T8 cannot be reconstructed from stock ETW alone**, and the capture did not positively distinguish the `IPCMessages`-gated rich `IPCMarker` payload; the parent-side dispatch split remains available only from the profiler JSON or the diagnostic patch. This run was OS-warm on this machine: max IPC 19.2 ms vs GHA cold-live-1's 197.4 ms — the parent font work still happened, but the files were already cached.

## 5. DirectWrite wait attribution (kernel evidence, parent PID 25436 / TID 30480)

| TX | Font-file `Create` opens inside window | `Read` syscalls | HardFaults on parent GeckoMain | ReadyThread (parent/content) |
|---:|---|---:|---:|---|
| 1 | 0 | 0 | 0 | 2 / 3 |
| 2 | 2 (CONSOLAI.TTF, CONSOLAZ.TTF) | 2 | 2 (64 KB each) | 10 / 3 |
| 3 | 9 (SEGUILI, SEGOEUISL, SEGUISLI, SEGOEUII, SEGUISBI, SEGOEUIZ, SEGUIBL, SEGUIBLI, …) | 2 | 3 (64 KB, 16 KB, 64 KB) | 16 / 4 |
| 4 | 3 (ARIALBI, ARIBLK, BAHNSCHRIFT) | 0 | 0 | 3 / 3 |
| 5 | 29 (BAHNSCHRIFT repeated) | 0 | 0 | 21 / 3 |
| 6 | 13 (CALIBRIL/I, CALIBRI/I, …) | 5 | 5 (61/28/28/28/65 KB) | 40 / 3 |

This is **direct kernel evidence** that, during the child's synchronous wait, the parent GeckoMain thread is opening actual font files (`\Device\HarddiskVolume3\WINDOWS\FONTS\*.ttf`) and taking file-backed hard faults — not JS execution and not an idle CPU loop. No DirectWrite-specific ETW provider exists on this host, so we cannot name DirectWrite-internal locks; and while `OpenPath` confirms font files, the `HardFault.FileObject` values were not resolved back to the same paths, so "mapped font page fault" is highly consistent but not individually proven. ReadyThread counts alone do not prove scheduling starvation.

## 6. Patch audit and fixes (P0/P1: applied to `fontipc-loadcmaps-diagnostic`)

Audit of `fontinit-diagnostic.patch` found and fixed:
- **P0 nested dispatch context**: replaced `sCurrentDispatchSeqno = seq; … sCurrentDispatchSeqno = -1;` in `DispatchMessage` with an RAII `AutoDispatchContext` that saves/restores the previous value, so nested `DispatchMessage` (sync handler re-entry via `ProcessPendingRequests`) and early returns cannot clobber the outer handler's seqno or leave cross-channel TLS pollution. Accessor now documented as valid only within a dispatch frame; `RecvInitializeFamily` emits `diag-no-dispatch-context` if seqno < 0 instead of silently using -1.
- **P1 child-send ID namespace**: added a dedicated `sNextChildSendId` counter; child send markers now use `childSendId` explicitly and document that the parent's `parentRequestId` is a different namespace joined only through the existing IPC marker identity (`otherPid + messageSeqno`), not by reusing a local number.
- **P1 parent handler identity**: `ContentParent::RecvInitializeFamily` now records `ChildID()` (globally unique per content process; one ContentParent ↔ one PContent channel, so `(ChildID, messageSeqno)` is a channel-scoped key) on `handler-enter/family/exit`; no unverified `base::ProcessId` numeric cast used.
- **P1 begin/end pairing**: `create-face-begin` now always has a `create-face-end` (success flag) including failure and SEH paths; `SetupFamilyCharMap` `aggregate-begin` now has explicit terminals on child async-send/no-index/no-faces paths; removed a duplicate `publish-end` in `InitializeFamily` (the matched pair lives in `AddFaces`).
- All patched files still brace/paren/bracket balanced; regenerated patch applies cleanly and reproduces the modified tree byte-for-byte (42 hunks; SHA-256 `397c937620e44f1c8478fa0de0c645c43aa179e309946d9b36ec0ab49345e1c3`, 44,286 bytes).

## 7. Supported conclusions vs unknowns

**Supported:** stock Firefox 162 Release emits IPCMarker events to ETW via `Mozilla.FirefoxTraceLogger` when `ipcmessages` is active and the session enables Generic `0x1`; a single ETL can carry Firefox IPC markers + Windows kernel FileIO/HardFault/ReadyThread events; during the child's sync IPC window the parent GeckoMain thread reads/opens Windows font files and incurs file-backed hard faults. Clock conversion is 100 ns ticks, and ETW header timestamps align with kernel events.

**Not determined by this capture:** exact T2/T4/T8 parent dispatch split (stock markers lack those fields; needs patch or profiler JSON); exact family identity/index/generation for parent loader vs child request (no measure); whether faults map to the same font files that were opened (FileObject→OpenPath resolution needed); a specific DirectWrite internal lock/wait (no provider); OS-cold magnitude replication (this host is warm, 19 ms max vs GHA cold 197 ms). **Rich IPCMarker payload gate remains unproven experimentally** — both positive and negative runs showed only feature-independent IPDL StackMarkers, and `MOZ_PROFILER_STARTUP` auto-enables IPCMessages, so there was no true negative. The ETW control path is validated; the source-level feature gate still needs a profiler-attached marker or patched build to demonstrate end-to-end.

## 8. Perturbation

WPR kernel keywords (FileIOInit/CSwitch/ReadyThread/SampledProfile) + 1 ms profiler sampling + ETW TraceLogging add overhead. The decoded pilot5 CSV was 10.3 GB for ~16 s; the host has ~7.9 GB free RAM, so file mode was used to avoid memory buildup. Timings here (max 19 ms) are for warm-cache triage only; they should not be used as a clean benchmark of unperturbed load. Dispatch-level comparisons must use a baseline captured without ETW/profiling.

## 9. Smallest next action

1. Re-run the **negative control decode** (tracerpt on `ffipc-negctl.etl`, filter my PIDs) and compare Mozilla-provider IPCMarker counts positive-vs-negative to quantify the gate.
2. Resolve `HardFault.FileObject` values in `C:\Windows\Temp\ffipc\ffipc-pilot5.etl` against the `Create.OpenPath`/FileObject map from the same ETL to prove that the hard faults are on the font files.
3. For exact family identity and T2/T4/T8, build the patched Firefox on a machine/toolchain that has the full REV checkout (a fork branch/worktree is already prepared in prior workspaces) and run the same no-BiDi capture; do not optimize before that.

**Final judgment (SUPERSEDED — see `LOADCMAPS-EVIDENCE-RECONCILIATION-AND-EXPERIMENT-DESIGN.md`):** the stock-release ETW capture is sufficient to **narrow the root cause to parent-side font-file I/O / mapped-page activity during the sync IPC wait** (and to falsify "JS compilation" for this run), but it is **not** sufficient to prove family identity or the dispatch microtimeline. A diagnostic Firefox build remains necessary for those; however, for the I/O-vs-scheduling question the ETW path is productive and can be pushed further without a build (items 1–2 above).

> **Amendment (Comment #5 reconciliation, this session):** the phrase "narrow the
> root cause to parent-side font-file I/O … during the sync IPC wait" above **overclaims**.
> pilot5 was warm-OS-cache with a max ≤19.2 ms IPC — it shows font paths mapped and
> faulted (evidence layers 1–3) but does NOT establish the faults *caused* the wait
> (layer 4). Bugzilla **Comment #5** (authoritative) is specifically that r1's
> **922.91 ms** is NOT attributed to parent font init — r1 parent had 184 Places/SQLite
> + 738 BiDi samples + ~0 font in-window, with two BiDi polls overlapping the wait.
> Separately, the GHA cold 294 ms **is** font-head-of-line (session-09, clock-corrected:
> 196/196 parent samples inside the dispatch delay are in `LoadCmapsRunnable::Run()`),
> which is a different path from r1. Full numeric reconciliation, four-layer decomposition,
> and the decisive cold×BiDi experiment are in the referenced newer report.

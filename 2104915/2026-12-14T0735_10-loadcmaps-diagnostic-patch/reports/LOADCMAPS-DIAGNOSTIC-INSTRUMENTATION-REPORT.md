# LOADCMAPS-DIAGNOSTIC-INSTRUMENTATION-REPORT.md

Diagnostic-only instrumentation for Bug 2104915. No optimization implemented, no production behavior changed, no Bugzilla edits, no Gecko production branch modified. All work is in the isolated workspace `S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic/`; all inputs were inventoried and hashed first (`evidence/input-evidence-manifest.json`, 180 files), and prior workspaces/profiles are unchanged.

## 1. Build feasibility

**Verdict: PARTIAL (patch-only). A diagnostic `xul.dll` cannot be built on this host as configured.** Full evidence: `analysis/build-feasibility.md`.

| Prerequisite | Status |
|---|---|
| Full Firefox source at REV `37cde210054934bf909a7b6bb83a4c3e51441d0f` | **ABSENT** — only a 53-file / 3.4 MB exact-REV corpus (no `mach`, `moz.build`, `build/`, `config/`, `browser/`) |
| MozillaBuild | **ABSENT** (`C:\mozilla-build`, `%USERPROFILE%\mozilla-build`, `.mozbuild`, `source`, `gecko` all missing) |
| MSVC / clang-cl | **ABSENT** (`cl`/`clang-cl` not found; VS install dir empty; `vswhere.exe` missing) |
| Windows SDK | **ABSENT** (only `UnionMetadata\Facade`; no `Include`/`Lib`) |
| Rust/cbindgen/NASM/make/yasm | Rust present under `C:\Users\takomi\.cargo\bin` but not on PATH; cbindgen/NASM/make/yasm absent |
| Existing objdir/build cache | **ABSENT** |
| Installed Firefox 162.0 | Release binary only; not a build tree |
| Disk | Sufficient (C: 110 GB, S: 77 GB free) — not the blocker |

The exact blocker list is: (1) no full source checkout at the pinned revision; (2) no MozillaBuild environment; (3) no MSVC/Windows SDK toolchain; (4) no build cache/objdir. No attempt was made to download all of Gecko or to build.

## 2. Exact patched files and source revision

Patch: [`patch/fontinit-diagnostic.patch`](../../patch/fontinit-diagnostic.patch) — 897 lines, 39 hunks, SHA-256 `a222238afc86c9de0da2df9771c298835c8448348b14f4e30e5463ceffe5005a`, 38,884 bytes.

| File (REV path) | Original lines | Patched lines | Δ lines | Verification |
|---|---:|---:|---:|---|
| `gfx/thebes/FontInitDiagnostics.h` (new) | — | 154 | +154 | SHA-256 `592cd815fd55209aabdf08b7fad8152851e544e533bd413fcbc824e7d8dba331` |
| `gfx/thebes/gfxPlatformFontList.cpp` | 121,128 B | 128,410 B | +142 | brace/paren balance PASS |
| `gfx/thebes/gfxDWriteFontList.cpp` | 96,457 B | 101,375 B | +94 | PASS |
| `gfx/thebes/SharedFontList.cpp` | 51,051 B | 52,988 B | +35 | PASS |
| `dom/ipc/ContentParent.cpp` | 292,196 B | 294,903 B | +56 | PASS |
| `ipc/glue/MessageChannel.cpp` | 85,020 B | 87,707 B | +50 | PASS |
| `ipc/glue/MessageChannel.h` | 31,538 B | 31,873 B | +6 | PASS |

Validation performed (not a compile):
- **Patch applies cleanly** with GNU patch 2.7.6 to the exact-REV originals and **reproduces the modified tree byte-for-byte** for all seven files (`scripts/verify_patch.py` → `PATCH REPRODUCES MOD TREE`).
- Brace/paren/bracket balance check passes for every original and patched file (`scripts/brace_check.py`).
- All marker macros/APIs used were verified against headers fetched at the **same REV**: `mozilla/ProfilerMarkers.h` (`PROFILER_MARKER_FMT`, `profiler_add_marker`), `mozilla/ProfilerUtils.h` (`profiler_current_process_id()/profiler_current_thread_id()`, `.ToNumber()`), `mozilla/BaseProfilerUtils.h`.
- All instrumentation sites and identities were re-read before editing: `gfxPlatformFontList.cpp` `LoadCmapsRunnable` class/`Run()`/`StartCmapLoading`/`InitializeFamily` pointer overload; `ContentParent.cpp:5732–5739` `RecvInitializeFamily`; `MessageChannel.cpp` `OnMessageReceivedFromLink:992`, `MessageTask::Post:1653`, `MessageTask::Run`, `DispatchMessage:1685/1747`; `gfxDWriteFontList.cpp` `GetFacesInitDataForFamily:1456–1539`, `CopyFontTable:399`, `ReadCMAP:505–579`; `SharedFontList.cpp` `AddFaces:208`, `SetupFamilyCharMap:638`.

This patch is **diagnostic-only** and intended for a separate diagnostic worktree/branch on a complete Firefox 162 checkout. It was **not compiled or executed**.

## 3. Instrumentation event schema

All events are Gecko Profiler markers named `FontInit` with a compact printf payload. Categories: `GRAPHICS` for font operations, `OTHER` for IPC scheduling. Every event carries parent PID/TID via `profiler_current_process_id()/profiler_current_thread_id()` and a parent-monotonic `TimeStamp` supplied by the profiler marker system. No file writes occur in the hot path.

Correlation IDs:
- **`loadTaskRunId`** — atomic counter, one per `LoadCmapsRunnable::Run()` invocation.
- **`familyOperationId`** — atomic counter, one per family initialization operation (from loader or receiver).
- **`requestId`** — atomic counter allocated in `ContentParent::RecvInitializeFamily`; joined to the IPC `messageSeqno` via `mozilla::ipc::CurrentDispatchSeqno()` (new diagnostic accessor declared in `MessageChannel.h`, defined in `MessageChannel.cpp`).

Thread-local context (`gfx/thebes/FontInitDiagnostics.h`) carries `{loadTaskRunId, requestId, familyOperationId, generation, familyIndex, faceIndex, loadCmaps, loadCmapsTask, syncRequest}` and is scoped with an RAII guard in `Run()` and in `RecvInitializeFamily`, so low-level DWrite/cmap markers are attributed to the background loader vs the synchronous IPC handler vs “other”.

Event families (exact `ev=` values):
- Loader lifecycle: `loadtask ev=enter|repost|complete|exit|cancel|schedule-create|schedule-reset-index|schedule-rejected-*|exit-stale-generation|…` with run id, generation, start/cursor index, task flag.
- Family identity/state: `family ev=begin|end|init-begin|init-end` with generation, family index, family key & display name (`fontlist::Family::Key()/DisplayName()`), face count, `IsInitialized()`, `IsFullyInitialized()`, `aLoadCmaps`.
- DWrite/cmap stages: `op ev=dwrite-enum-begin/end`, `create-face-begin/end`, `cmap-table-begin/end`, `copy-fonttable-begin/end`, `readcmap-begin/end|skip`, `eager-face-begin/end`, `publish-begin/end`, `aggregate-begin/end|published-*`, with generation/index/face index/operation id/context ids and int values (e.g. table tag, table size, face counts, success flags).
- IPC lifecycle: `ipc recv|task-post|task-run|dispatch|reply` markers in `MessageChannel.cpp` with seqno, xid, `sync`, priority, side, PID/TID; `FontInit recv ev=handler-enter|handler-family|handler-exit` in `ContentParent::RecvInitializeFamily` with requestId, seqno, generation, family index, key, `aLoadCmaps`, before/after state and face count.

Family identity uses **generation + index + key** (name only for readability), never name alone, as required.

## 4. Correlation design

Parent-side T2/T4/T8 are in one parent clock; all parent markers use the same profiler `TimeStamp`. Join model:

```text
loadTaskRunId -> familyOperationId -> (generation, family index, key)
requestId     -> handler markers + familyOperationId -> (generation, family index, key)
requestId     -> ipc recv/task-post/task-run/dispatch/reply (seqno)
```

The diagnostic `ipc dispatch` marker is emitted in `DispatchMessage` immediately before `DispatchSyncMessage` (production `endpoint` receiving marker same location), and `recv ev=handler-enter` is emitted at the true `RecvInitializeFamily` entry. The distinction requested in the task is preserved:

```text
ipc recv (T2, transport)
  -> ipc task-post (pending queue)
  -> ipc task-run / ipc dispatch (T4 proxy)
  -> FontInit recv ev=handler-enter (actual receiver entry)
  -> family init-begin/init-end (T5/T6)
  -> FontInit recv ev=handler-exit (T7)
  -> ipc reply (T8)
```

No existing `endpoint` semantics were changed or relabeled.

Cross-process: child-side `sync-send-begin/return` markers are emitted in the child's own clock with generation/index/`aLoadCmaps`; they carry the local allocation id and rely on the IPC seqno for cross-process matching. No raw cross-process timestamp comparison is required. The prior profile established two offset estimates (`meta.startTime` 1090.4839 ms; QPC/IPC 1090.2426–1090.2728 ms), which must be recorded as calibration with error bounds if wall-clock alignment is needed.

## 5. Same-family vs different-family measurement plan

The emitted fields permit the exact join table the task requires:

| TX | Requested family (generation/index/key) | `LoadCmapsRunnable` family (generation/index/key) | Same identity? | Handler work |
|---|---|---|---|---|

For each `requestId`, read `recv ev=handler-family` (requested identity) and the overlapping `loadtask ev=begin`/`family ev=begin/end` records (background identity). Match on `(generation, family index, key)`; compare `handler-enter`/`handler-exit` timestamps to the loader's `family begin/end` window; check `handler init-begin/init-end` and `readcmap-begin/end` attribution (`loadTaskRunId` vs `requestId`). This directly decides TX3/TX4 same-family vs different-family without CSS inference. The no-BiDi capture matrix in §9 supplies OS-cold and warm trials.

## 6. DirectWrite stage measurement plan

`gfx/thebes/gfxDWriteFontList.cpp` and `SharedFontList.cpp` emit per-stage markers inside the thread-local actor context: DWrite family enumeration begin/end, per-face `CreateFontFace` begin/end, `TryGetFontTable(cmap)` begin/end with table size, `gfxFontUtils::ReadCMAP` via existing label plus `readcmap-begin/end` with cmap size, `CopyFontTable` begin/end, `Family::AddFaces` publication begin/end/skip, `Family::SetupFamilyCharMap` aggregation begin/end/published-merged/shared. Because each marker carries `loadTaskRunId` or `requestId`, the profile separates background-loader costs from synchronous-handler costs and “other” callers. Face index is included where available. Marker pairs give per-stage wall spans; the profiler's `threadCPUDelta` on samples gives CPU, allowing “inside DirectWrite wait” vs CPU parsing to be separated.

## 7. WPR/ETW feasibility and command plan

Full report: `analysis/wpr-etw-feasibility.md` (raw evidence in `raw/`; concise summary in `analysis/wpr-etw-feasibility-summary.md`).

Findings in this environment:
- `wpr.exe` v10.0.26100 present (`C:\Windows\System32\wpr.exe`), state "not recording"; built-in profiles include `FileIO`, `CPU`, `DiskIO`, `GeneralProfile`, `VirtualAllocation`. Default memory ring for `FileIO.light+CPU.light` would need ≈3.1 GB RAM; use `-filemode` for bounded buffers.
- **No DirectWrite/DWrite/FontCache ETW provider exists** (exhaustive enumeration: 1146 logman + 1038 WPR providers; `Microsoft-Windows-DirectWrite`, `-DWrite`, `-FontCache` all absent; dwrite.dll/FontCache carry no such provider string). DWrite-internal work can only be inferred indirectly.
- Kernel providers **are** available and give process/thread-level attribution: `Windows Kernel Trace {9E814AAD-…}` (fileio/disk/pf/hf/cswitch/virtalloc/profile keywords), `Microsoft-Windows-Kernel-File {EDD08927-…}` (per-op Create/Read/Close + FILENAME keyword for path), `Microsoft-Windows-Kernel-Memory/Disk/Process`; `Microsoft-Windows-Win32k {8C416C79-…}` exposes a `Fonts` keyword (0x100000000, task `FontLoadAttempt`) as a weak signal.
- **Strong enabler (verified at REV):** Firefox 162 registers a TraceLogging provider `Mozilla.FirefoxTraceLogger` GUID `{c923f508-96e4-5515-e32c-7539d1b10504}` (`tools/profiler/core/ETWTools.cpp:25–30`). The `IPCMarker` payload emits to ETW via `IPCMarker::OutputMarkerSchema → ETW::OutputMarkerSchema` (`ipc/glue/MessageChannel.h:795–808`; `EmitETWMarker`/`OutputMarkerSchema` in `tools/profiler/public/ETWTools.h:326/396`), carrying fields startTime/endTime/otherPid/messageSeqno/messageType/phase/sync/threadId. **Consequence:** even the *unpatched release* Firefox 162 already writes the T2/T4/T8 IPC marker timeline into the same ETL as the kernel file I/O, giving a clock-aligned join without a custom build. Caveat: the provider registers on profiler/ETW init, so it is not in the static `logman query providers` snapshot — verify it live.
- **Elevation required:** current user is Medium IL and not in Administrators or Performance Log Users; kernel ETW start will be access-denied. `gsudo` is available on PATH.
- Tooling: `wpa.exe`/`xperf.exe` are not installed (no Windows Performance Toolkit; Kits dir has only `UnionMetadata`), but `tracerpt.exe` is present and can dump ETL→CSV without symbols. WPA analysis needs WPT + symbols (MS symbol server for ntoskrnl/dwrite; Mozilla server for xul/firefox).
- Disk: `C:` is NVMe (110 GB free) — write ETL there; `S:` is a USB HDD workspace, not suitable for ETL. ≈7.9 GB RAM free, so prefer file mode and a short window.

Prepared custom profile: `raw/FontIO.wprp!FontIO` — FileIO + DiskIO + HardFaults + CSwitch + SampledProfile + VAMap + Win32k `Fonts`, 128 MB buffers, file mode. Core commands (elevated; **not executed here**):

```bat
wpr -start "S:\apps\llm\agentwork\.tmp\fontipc-loadcmaps-diagnostic\raw\FontIO.wprp!FontIO" -filemode -recordtempto C:\PerfLogs\fontio
rem ... run the instrumented no-BiDi capture; cover the exact T2->T4 window ...
wpr -stop C:\PerfLogs\fontio\font-init.etl "Firefox DWrite font init T2-T4" -compress
tracerpt C:\PerfLogs\fontio\font-init.etl -o C:\PerfLogs\fontio\font-init.csv -of CSV -lr
```

Alternative `logman` trace that also captures the Firefox IPC provider:

```bat
logman create trace FontEtl -ets -p "Windows Kernel Trace" 0x700F517 -stackwalk FileCreate+FileRead+FileClose+PagefaultHard -p "Mozilla.FirefoxTraceLogger" 0x1 0x5 -o C:\PerfLogs\fontio\font.etl -f bincirc -max 512
```

Attribution/discrimination rules: attribute an event to the parent only if PID/TID match the parent GeckoMain and the timestamp lies inside the exact T2→T4 window (timestamp overlap alone is insufficient). Disk read = Kernel-File Create/Read with Filename matching `...\Fonts\*.ttf/.ttc/.otf` plus OperationEnd duration; mapped page fault = hard/soft fault into a file-backed VAD (VAMap) with no ReadFile op; DirectWrite internal wait = parent thread CSwitch→Blocked (e.g. ALPC to FontCache svchost) with no file/fault activity; CPU parsing = sampled CPU + profiler `threadCPUDelta`. No trace was recorded in this investigation, so no disk-I/O claim is made.

## 8. Instrumentation overhead plan

- All markers go through `PROFILER_MARKER_FMT`/`profiler_add_marker`, which check `profiler_is_collecting_markers()` and are no-ops when the profiler is off; no synchronous log writes or filesystem operations in the hot path, no new MOZ_LOG module or pref.
- Estimate volume: ~6 IPC markers/request × 6 requests + ~10 loader/family markers per run + per-face markers only when faces are processed (<100–200 markers per capture). Well within a 32 MiB profiler buffer.
- Baseline measurement: run 3 uninstrumented `--screenshot` captures and 3 instrumented captures with identical page/viewport; compare content IPC intervals (six `PContent::Msg_InitializeFamily` durations), parent T2→T4/T4→T8 values, and total wall time. Acceptance: no systematic >5 % change in the six IPC durations; if exceeded, reduce per-face markers first.
- If custom buffering were ever required, use a bounded preallocated buffer drained after the capture; not used in this patch.

## 9. Was the diagnostic binary actually built?

**No.** For the reasons in §1: no full source checkout, no MozillaBuild, no MSVC/Windows SDK, no objdir. The patch is source-accurate and validated textually, but was **not compiled, linked, or executed**. No runtime family identity was measured; no WPR trace was recorded.

## 10. Smallest next action required

On a machine with a complete Firefox 162 source checkout at REV `37cde210054934bf909a7b6bb83a4c3e51441d0f`, MozillaBuild + MSVC/SDK/Rust/cbindgen/nasm, and sufficient disk:

1. Create a diagnostic worktree/branch from that REV; apply `patch/fontinit-diagnostic.patch` with `git apply` (`--check` first).
2. Build Firefox with the startup profiler enabled (`MOZ_PROFILER_STARTUP=1`, interval 1 ms, features including `ipcmessages,processcpu,stackwalk`; marker collection is on when profiling).
3. Run the existing no-BiDi `--screenshot` harness on the fixed live-page snapshot: Trial A = OS-cold first process on a fresh VM/runner; Trial B = OS-warm, fresh profile, new process; Trial C = reuse initialized profile if practical. Three independent OS-cold trials are ideal. Do **not** use WebDriver/BiDi, `script.evaluate`, DOM polling, geometry/computed-style probes, or DevTools.
4. Decode `FontInit` markers, join `loadTaskRunId`/`requestId`/`familyOperationId`, fill the §5 table, and compare with an uninstrumented baseline for overhead. Optionally capture an elevated WPR `DiskIO.light+FileIO.light+CPU.light` trace in the same window.

This is the minimum path to a trustworthy instrumented capture that answers both central questions. No optimization or production change is implied.

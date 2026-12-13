# WPR / ETW feasibility — profiling Firefox DirectWrite font initialization

Date: 2026-12-14 · Host: TKMNOPC, Windows 11 Pro 10.0.26300.10251 x64 · Mode: READ-ONLY (no trace started; only WPR/logman help+status/queries run)

Subject question: can WPR/ETW attribute the font-file work behind the parent-side
`PContent::Msg_InitializeFamily` (aLoadCmaps) transactions — the wall window the prior
Gecko-profiler analysis labels **T2 → T4** — to the Firefox parent process/thread, and
separate disk reads vs. memory-mapped page faults vs. DirectWrite internal waits?

Raw command evidence is archived in `S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic/raw/`.

---

## Verdict summary

**Feasible with a real constraint, and one strong enabler found late.**

1. **There is NO DirectWrite / DWrite / FontCache ETW provider on this machine.** Exhaustive
   enumeration of 1146 `logman`-visible providers and 1038 WPR-installed providers found no
   `Microsoft-Windows-DirectWrite`, `Microsoft-Windows-DWrite`, `Microsoft-Windows-FontCache`,
   or any font-named provider. `dwrite.dll` / `FontCache.dll` strings contain no
   `Microsoft-Windows-*Font*`/`*DWrite*` provider name. So a **DirectWrite-internal** wait
   (e.g. font-driver RPC, DWrite cache lookups) is **not directly observable via a DWrite provider**.

2. **But the OS *kernel* providers ARE present and give the attribution we need indirectly**:
   `Windows Kernel Trace` (the NT-kernel logger, GUID `{9E814AAD-3204-11D2-9A82-006008A86939}`)
   exposes the FileIO / DiskIO / HardFaults / PageFault / CSwitch / SampledProfile / ProcessThread
   keyword set, plus `Microsoft-Windows-Kernel-File` (per-operation Create/Read/Close/... with path),
   `Microsoft-Windows-Kernel-Memory` (MemInfo/working-set/ACG), `Microsoft-Windows-Kernel-Disk`,
   `Microsoft-Windows-Kernel-Process`. This lets us see *every* file open/read and *every* hard
   page fault the parent thread does during the window — which is how a font file gets touched,
   whether by explicit `ReadFile` or by `MapViewOfFile` demand-paging.

3. **`Microsoft-Windows-Win32k` has a `Fonts` keyword (`0x0000000100000000`)** with a
   `FontLoadAttempt` task (value 260). This is the closest thing to a font-specific provider that
   exists; it is the GDI/DWrite-into-win32k font-load path, useful as corroboration but not
   equivalent to a DWrite provider (win32k font hooks may not fire for the DirectWrite
   user-mode font-face read that loads CMaps; treat as weak signal).

4. **MAJOR ENABLER — Firefox 162 emits its own ETW provider carrying the IPC markers.**
   Confirmed in source and binary:
   - `tools/profiler/core/ETWTools.cpp` defines a TraceLogging provider
     `"Mozilla.FirefoxTraceLogger"`, GUID **`{c923f508-96e4-5515-e32c-7539d1b10504}`**.
   - `ipc/glue/MessageChannel.h` `IPCMarker` (`Name = "IPC"`) is translated through
     `ETW::OutputMarkerSchema` with fields: `startTime, endTime, otherPid, messageSeqno,
     messageType, side, direction, phase, sync, threadId` — i.e. **Firefox's own T2/T4 IPC
     markers are emitted onto ETW** once ETW collection is enabled for that provider.
   - `ETWTools.h`: `_tlgWriteTransfer(kFirefoxTraceLoggingProvider, ...)` is gated by
     `gETWCollectionMask` / `IsProfilingGroup(Group)`. The IPC marker group is
     `ETWMarkerGroup::Generic = 1` (group bits: Generic=1, UserMarkers=2, Memory=4,
     Scheduling=8, Text=16, Tracing=32). The enable callback `ETWEnableCallback` sets
     `gETWCollectionMask = aMatchAnyKeyword` and flips `SetETWCollectionActive()` — so **enabling
     the provider with keyword bit `0x1` (Generic) inside the WPR/logman session makes the
     *running* Firefox start emitting IPC markers into the same ETL.** The shipped
     `xul.dll` (Firefox 162.0) contains the strings `Mozilla.FirefoxTraceLogger`
     (offset 159940401), confirming the release build has this compiled in.
   - Caveat to verify at trace time: this provider was **NOT** in the `logman query providers`
     snapshot (it registers via `TraceLoggingRegisterEx` during profiler init). Before relying on
     it, confirm it appears with `logman query providers "Mozilla.FirefoxTraceLogger"` while
     Firefox + profiler is running. If it never registers in a plain (non-`MOZ_PROFILER_STARTUP`)
     launch, fall back to the kernel evidence only, or pair the ETW trace with the Gecko profiler
     JSON that already yields T2/T4 (`profile-cold_live_*.json`).

**Net:** We can bound each InitializeFamily transaction to the parent (GeckoMain) PID/TID and,
inside the same wall window, observe every file-open/read and hard fault by the parent thread.
We **cannot** see inside DirectWrite itself (no DWrite provider); we infer DWrite work from its
kernel-side file/memory/CPU/wait footprint. This is sufficient to answer "is the T2→T4 time disk
I/O of font files, demand-paging of mapped font data, or a non-I/O wait?".

---

## 1. WPR availability, version, profiles, mode behavior

- `wpr.exe` present: `C:\Windows\System32\wpr.exe`, **version 10.0.26100 (CoreSystem)**.
- `wpr -status` → **"WPR is not recording"** (no active session; safe to reason about start).
- `wpr -profiles` (saved: `raw/wpr-profiles.txt`) lists 30 built-in profiles. Relevant ones:
  `GeneralProfile`, `CPU`, `DiskIO`, `FileIO`, `VirtualAllocation`, `Registry`, `Heap`,
  `Pool`, `ReferenceSet`, `ResidentSet`. Each supports `.light` / `.verbose` variants.
- `wpr -help start/stop/status/providers/tracing/advanced/profiles` captured in
  `raw/wpr-help-*.txt`. Key facts:
  - Up to 64 `-start` profiles per command; each `[<file.wprp>!]<profile>[.{light|verbose}]`.
  - **Default is memory mode** (bounded in-RAM ring); `-filemode` writes straight to `.etl`.
  - `-recordtempto <path>` chooses the temp/working folder.
  - `-stop <file.etl> "<description>" [-compress] [-skipPdbGen] [-force]` flushes+merges.
  - `-cancel`, `-merge`, `-marker <scenario> [-flush]`, `-flush`, `-capturestateondemand`,
    `-instancename` (parallel sessions), `-disablepagingexecutive`.
  - OnOffScenario support is present in the binary (strings `OnOffScenario`,
    `onoffpretracecommand`, `onoffposttracecommand`, `onoffresultspath`), i.e. WPR can be
    driven as a start/stop autologger scenario, but `wpr -help` does not document the flag
    inline; treat scenario mode as optional, not required for this task.

### Built-in profile keyword content (from `wpr -profiledetails ...`, saved under `raw/`)

- `FileIO.light` system keywords: `CpuConfig DiskIO FileIO FileIOInit HardFaults IdealProcessor
  Loader ProcessCounter ProcessThread ThreadPriority`.
- `CPU.light`: `CpuConfig CSwitch IdealProcessor Loader MemoryInfo Power ProcessThread
  ReadyThread SampledProfile ThreadPriority`.
- `FileIO.light + CPU.light` combined (saved `raw/builtin-FileIO-light-CPU-light-filemode.txt`)
  is exactly the union we want for I/O + CPU + context switches.
- `FileIO.verbose` adds **System Stacks**: `FileCreate FileCleanup FileClose FileRead FileWrite
  FileSetInformation FileDelete FileRename FileDirEnum FileFlush FileQueryInformation FileFSCTL
  FileOpEnd FileDirNotify ThreadDCEnd` — call stacks on file ops (heavier, but the only built-in
  that stacks file operations, which is what attributes a read to the *caller* code path).
- `CPU.verbose` adds stacks `CSwitch ReadyThread SampledProfile` and enables `Microsoft-Windows-Win32k
  0x402000 : Stack`.
- **No built-in profile turns on soft (all) page faults**; only `HardFaults` is used. The full
  WPR system-keyword vocabulary (from the schema validator) *does* include `AllFaults`, `VAMap`,
  `Filename`, `SynchronizationObjects`, `SystemCall` — so these must come from a **custom .wprp**
  (see §5).

---

## 2. ETW providers relevant to the question (exact names/GUIDs found)

Source of truth: `raw/logman-providers.txt` (1146 providers) + `raw/wpr-providers-installed.txt`
(1038) + targeted `logman query providers "<name>"` keyword dumps.

| Purpose | Provider name | GUID | Status |
|---|---|---|---|
| Kernel FileIO/DiskIO/PageFault/CSwitch/Profile/ProcessThread | `Windows Kernel Trace` | `{9E814AAD-3204-11D2-9A82-006008A86939}` | PRESENT (`raw/provider-windows-kernel-trace.txt`) |
| Per-file-name Create/Read/Write/Close ops | `Microsoft-Windows-Kernel-File` | `{EDD08927-9CC4-4E65-B970-C2560FB5C289}` | PRESENT |
| Mem info / working set / ACG | `Microsoft-Windows-Kernel-Memory` | `{D1D93EF7-E1F2-4F45-9943-03D245FE6C00}` | PRESENT |
| Disk | `Microsoft-Windows-Kernel-Disk` | `{C7BDE69A-E1E0-4177-B6EF-283AD1525271}` | PRESENT |
| Process/thread/image | `Microsoft-Windows-Kernel-Process` | `{22FB2CD6-0E7B-422B-A0C7-2FAD1FD0E716}` | PRESENT |
| Font load (win32k GDI/DWrite hook) | `Microsoft-Windows-Win32k` (kw `Fonts`=0x100000000, task `FontLoadAttempt`) | `{8C416C79-D49B-4F01-A467-E56D3AA8234C}` | PRESENT (`raw/provider-win32k.txt`) |
| Firefox IPC + marker stream | `Mozilla.FirefoxTraceLogger` | `{C923F508-96E4-5515-E32C-7539D1B10504}` | **In binary+source; NOT yet in provider list** (registers on profiler/ETW init — verify live) |
| DirectWrite itself | `Microsoft-Windows-DirectWrite` / `-DWrite` / `-FontCache` | — | **NOT FOUND** (explicitly queried; `logman`→"Element not found"; `wevtutil gp`→"cannot find the file specified") |

Kernel-File task vocabulary (from `raw`/`wevtutil gp Microsoft-Windows-Kernel-File`):
`NameCreate NameDelete Create Cleanup Close Read Write SetInformation SetDelete Rename DirEnum
Flush QueryInformation FSCTL OperationEnd DirNotify DeletePath RenamePath SetLinkPath SetLink
CreateNewFile SetSecurity QuerySecurity SetEA QueryEA`. Keywords: `KERNEL_FILE_KEYWORD_FILENAME
0x10`, `..._FILEIO 0x20`, `..._OP_END 0x40`, `..._CREATE 0x80`, `..._READ 0x100`, `..._WRITE 0x200`.

`Windows Kernel Trace` keyword map (from `raw/provider-windows-kernel-trace.txt`) — the
authoritative kernel mask we need:
`process 0x1, thread 0x2, img 0x4, proccntr 0x8, cswitch 0x10, dpc 0x20, isr 0x40, syscall 0x80,
disk 0x100, file 0x200, diskinit 0x400, dispatcher 0x800, pf 0x1000, hf 0x2000, virtalloc 0x4000,
net 0x10000, registry 0x20000, alpc 0x100000, splitio 0x200000, driver 0x800000, profile 0x1000000,
fileiocompletion 0x2000000, fileio 0x4000000`.

---

## 3. Can this shell/user start ETW sessions? (privilege analysis)

- Current user: `tkmnopc\takomi` (SID ...-1002), token integrity **Medium (S-1-16-8192)**.
- Group membership (`raw/whoami-groups.txt`): `Users`, `Remote Desktop Users`, `INTERACTIVE`,
  `Authenticated Users`, `Local account`. **NOT** in `Administrators` (that group contains
  `Administrator`, `tkmta`), **NOT** in `Performance Log Users` (group is empty of this user).
- `whoami /priv` (`raw/whoami-priv.txt`): only `SeChangeNotifyPrivilege` enabled; **no**
  `SeDebugPrivilege`, no elevated privileges.

**Consequence:** Kernel ETW sessions (`wpr -start`, `logman create trace ... -p <kernel>`,
enabling `Windows Kernel Trace`) **require membership of Administrators OR "Performance Log
Users"**. As `takomi` (medium IL, plain user) starting a kernel trace will fail with
`Access is denied` / ERROR_ACCESS_DENIED. This was not actually triggered (read-only), but the
token facts are conclusive.

→ **Prerequisite: run the trace from an elevated prompt** (an admin/elevated shell, e.g. via
`gsudo` which is on PATH at `C:\Program Files\gsudo\Current`, or the `Administrator` account, or
add `takomi` to Performance Log Users and relaunch). Only *user-mode* providers could be started
without elevation; but our core evidence (FileIO/HardFault/CSwitch) is kernel, so elevation is
mandatory for this plan.

---

## 4. Trace analysis tooling (WPA / xperf) — NOT INSTALLED

- `wpa.exe`, `xperf.exe`, `wpaexporter.exe` are **absent**: not on PATH (`where` → "not found"),
  and the standard folders do not exist:
  `C:\Program Files (x86)\Windows Kits\10\Windows Performance Toolkit` — MISSING (only
  `10\UnionMetadata\Facade` exists under `Windows Kits\10`); `...\8.1\...` — MISSING.
  `Windows Kits\Installed Roots\10.0.22621.0` registry key exists but has **no `KitsRoot` install**
  (only "Installed Options" flags), i.e. the Windows SDK/WPT were never fully installed here.
- `tracerpt.exe` **IS present** (`C:\Windows\System32\tracerpt.exe`, v10.0.26100). It can convert
  an `.etl` to CSV/EVTX/XML **without WPA and without symbols** (`tracerpt trace.etl -o dump.csv
  -of CSV`), giving raw event rows. This is the on-machine fallback for quantitative analysis.

**Implication:** The rich "Computation / Disk I/O / Memory / CPU (Precise)" WPA graphs and
stack-flame attribution require installing the **Windows Performance Toolkit**
(part of Windows SDK, ~few hundred MB) — not present. Until then, analysis is limited to
`tracerpt`-dumped CSV + scripts, OR read the ETL on another machine that has WPA + symbols.
**WPA also needs symbols** (`firefox.pdb`, `xul.pdb`, `dwrite.pdb`, `ntoskrnl.pdb`) from
Microsoft + Mozilla symbol servers to attribute stacks to DirectWrite functions; the archived
profile shows xul breakpadId `1E17D5D760F3980C4C4C44205044422E1` / codeId `6B106691` — Mozilla's
public crash symbol server can supply xul/firefox symbols; MS symbol server supplies dwrite/nt
symbols. Without symbol access, WPA stacks resolve only to module+offset.

---

## 5. Executable low-overhead trace plan (NOT executed)

### 5a. Preferred: WPR with a custom `.wprp` (single session, kernel + Win32k Fonts)

A validated custom profile is saved at
`S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic/raw/FontIO.wprp` and passes
`wpr -profiledetails ...!FontIO` (file mode, 64×1024 KB buffers/collector = 128 MB total RAM,
well under the 7.8 GB free). Keywords: `ProcessThread CSwitch ReadyThread SampledProfile FileIO
FileIOInit DiskIO HardFaults VAMap VirtualAllocation`; Stacks `FileCreate FileRead FileClose
PagefaultHard CSwitch ReadyThread SampledProfile`; event provider
`Microsoft-Windows-Win32k 0x100000000 level 5 (Verbose)`.

Run **from an elevated shell**:

```bat
:: start (writes ETL directly to C: — see disk note in 5d)
wpr -start "S:\apps\llm\agentwork\.tmp\fontipc-loadcmaps-diagnostic\raw\FontIO.wprp!FontIO" ^
    -filemode -recordtempto C:\PerfLogs\fontio

:: ...launch Firefox / reproduce the InitializeFamily T2->T4 window (see 5c)...

wpr -status                          :: confirm recording
wpr -stop  C:\PerfLogs\fontio\font-init.etl "Firefox DWrite font init T2-T4" -compress
```

Minimal built-in alternative (no custom file, fewer knobs, **no soft page faults / no stacks**
unless verbose):

```bat
wpr -start FileIO.verbose -start CPU.light -start DiskIO.light -filemode
:: reproduce window
wpr -stop C:\PerfLogs\fontio\font-init.etl "Firefox font init" -compress
```

Use `FileIO.verbose` (not `.light`) if you want **call stacks on the font file reads** — that is
the single most useful signal for "which Firefox/DWrite code opened the font", at the cost of
~2–5× event volume. Add `-start GeneralProfile.light` only if you need broader context (it also
turns on Registry/DPC/Interrupt — more noise).

### 5b. Alternative: `logman` with explicit kernel provider + mask (finer control, user-mode Firefox provider together)

```bat
:: -p "Windows Kernel Trace" <systemconfig keyword mask>  ; plus Firefox ETW provider
logman create trace FontEtl -ets ^
  -p "Windows Kernel Trace" 0x432000 -stackwalk FileCreate+FileRead+FileClose+PagefaultHard ^
  -p "Mozilla.FirefoxTraceLogger" 0x1 0x5 ^
  -o C:\PerfLogs\fontio\font.etl -f bincirc -max 512 -bs 1024 -nb 64 512 -mode eventtrace
```

Kernel mask `0x432000` = `pf(0x1000) + hf(0x2000) + virtalloc(0x4000) + fileio(0x4000000 is not in 32b...)`
— note logman uses the 64-bit kernel keywords; the safe explicit set for our window is:
`process|thread|img|cswitch|fileio|fileiocompletion|disk|pf|hf|virtalloc|profile`
= `0x1|0x2|0x4|0x10|0x4000000|0x2000000|0x100|0x1000|0x2000|0x4000|0x1000000`
= **`0x700F517`**. Enabling the Firefox provider with keyword `0x1` (Generic group) activates
Firefox's ETW IPC-marker emission through the same callback.

Stop + convert without WPA:

```bat
logman stop FontEtl -ets
tracerpt C:\PerfLogs\fontio\font_000001.etl -o C:\PerfLogs\fontio\font.csv -of CSV -lr
```

`-stackwalk` (logman) / `System Stacks` (wprp) are what attach a **thread stack** to each
FileIO/page-fault/CSwitch event — necessary to name `dwrite.dll!...` frames once symbols exist.

### 5c. Correlating with the Firefox parent PID/TID and the exact T2→T4 wall window

From the prior analysis (`../fontipc-path-b-investigation/analysis/phaseA-parent-correlation.json`
and `phaseA-transaction-table.md`): the transactions are `PContent::Msg_InitializeFamily` sync IPC,
observed on the **parent GeckoMain thread**, and the profiles record `parent_pid` (e.g. 8580 in
cold_live_1) and content PIDs/TIDs. The interval durations (ms) for cold_live_1 are:
tx1 6.71, tx2 0.373, tx3 **197.36**, tx4 64.17, tx5 0.210, tx6 25.23 — with tx3/tx4/tx6 being the
material windows to target.

Correlation chain (all fields are *in the same ETL*, so no cross-tool clock sync needed if using
the Firefox provider):

1. **PID/TID → OS TID.** The kernel trace identifies every I/O/fault by `(ProcessId, ThreadId)`.
   `Mozilla.FirefoxTraceLogger`'s `IPCMarker.threadId`/`otherPid` carry the OS thread id and the
   peer pid. Map the parent's OS TID by matching the kernel `ProcessStart/ThreadStart`
   (`Microsoft-Windows-Kernel-Process`) and the `firefox.exe` image-load events, or from
   `Get-CimInstance Win32_Process -Filter "Name='firefox.exe'"` (parent PID = the one whose
   command line has **no** `-contentproc`; observed live: PID 31756 is parent, 36324/37240 are
   `-contentproc ... -parentPid 31756`).
2. **T2 (send) and T4 (reply received) wall stamps.** If the Firefox ETW provider registers, the
   `IPC` marker rows with `messageType=InitializeFamily`, `side=parent`, `phase=`/`sync=true`, and
   their `startTime`/`endTime` give T2/T4 boundaries directly in the ETL timeline. Otherwise, take
   T2/T4 from the Gecko profiler JSON (`profile-cold_live_*.json` SplitStackMarker phase-2/phase-3)
   and align the two timelines by (a) the common `messageSeqno`, and (b) a coarse anchor: fire a
   known `wpr -marker "T2T4_repro"` scenario event at the same instant the harness logs its base
   timestamp, then offset profiler-ms → ETL-100ns by that shared anchor.
3. **Attribute events inside [T2,T4] on the parent TID:** select FileCreate/FileRead/MapView,
   HardFault/VAMap, and CSwitch (WaitReason) whose `ThreadId == parentTid` and timestamp falls in
   the window; group by file path / VAD.

### 5d. What each I/O event must carry to attribute it to the parent

An event counts as "parent-attributed" only if it resolves all of:
- **Process id + thread id** (present on every kernel FileIO/DiskIO/Fault/CSwitch event).
- **Timestamp** (100 ns; `-ct system` or `cycle`) inside [T2, T4].
- **Operation type** (Create / Read / QueryInformation / MapView / hard-fault / wait).
- **Duration** — for I/O: pair `KERNEL_FILE_KEYWORD_CREATE/READ` start with `OperationEnd`
  (`KERNEL_FILE_KEYWORD_OP_END`, task `OperationEnd`) or FileIO-init/complete (`fileiocompletion`)
  to get latency; for a wait: CSwitch pair (Thread→WaitReason→next switch) gives blocked time.
- **Path** — only with `Microsoft-Windows-Kernel-File` + `KERNEL_FILE_KEYWORD_FILENAME 0x10`
  (or the kernel `file`/`Filename` keyword) is the **file name** emitted; the bare `Windows Kernel
  Trace` FileIO keyword gives FileObject+size but not the string path. So the plan must include
  `Microsoft-Windows-Kernel-File` (Create+Read+Filename keywords) to see `...\Fonts\*.ttf/.ttc/.otf`.
  (Font dir on this host: `C:\Windows\Fonts`; the DWrite font cache lives under
  `%windir%\System32\config\...` / `ProgramData\Microsoft\Windows\FontCache`.)

Note the volume of `Filename`+per-op events is the main size driver; it's justified because it is
the only way to prove "this read is a font file".

### 5e. Distinguishing font-file disk read vs. memory-mapped page fault vs. DirectWrite internal wait

| Hypothesis | Kernel/ETW signature (parent TID, in [T2,T4]) |
|---|---|
| **Explicit font-file disk read** | `Microsoft-Windows-Kernel-File` `Create`+`Read` (+`Filename` = `...Fonts\X.ttf`) → `OperationEnd` with non-trivial duration; corroborated by `Windows Kernel Trace disk`/IO packets to volume 0 (NVMe). |
| **Memory-mapped demand page fault** | `HardFault` (hf keyword / `HardFaults`) or soft `pf` with an **image-name / file-backed VAD** (`VAMap`/`virtalloc` shows `MapViewOfFile` of the font file); the fault's address maps into a file-backed region → DWrite `CreateFileMapping`+`MapViewOfFile` path. Distinguishes from (a) because there is a fault, not a `ReadFile` op. |
| **DirectWrite *internal* wait (no disk)** | Parent TID goes **Blocked** in `CSwitch` with a WaitReason (e.g. `LpcSend`/ALPC `alpc 0x100000` to a font-cache service, or `Executive`/`Mutex`/`EventPair`), **no** FileIO and **no** hard fault of that thread during the blocked span. Because there is no DWrite provider, this is inferred from "the parent is waiting on something that is neither disk nor its own page fault". `Microsoft-Windows-Win32k Fonts`/`FontLoadAttempt` firing here (or not) is the weak discriminator for the win32k font path specifically. |

FontCache service on this host: `FontCache` running as `svchost.exe -k LocalService` (PID 4616 at
capture time); a `PsDiskIoAttribution`/ALPC trace can show requests routed to it. Because
DirectWrite's CMap/face metadata largely comes from the **FontCache** service over ALPC/LPC, a
`alpc 0x100000` keyword trace helps separate "parent waits on FontCache RPC" from "parent reads
font bytes itself".

### Overhead & trace-size bounds

- **Clock:** use default; `-ct system` is fine. Firefox T2→T4 windows are sub-second to ~200 ms,
  so keep the trace window short (a few seconds of wall time around the repro) and prefer
  **memory mode** (`wpr` default, bounded ring) or a custom profile with modest buffers, then
  `-stop` immediately after the window.
- **Built-in memory-mode ring sizes (from `-profiledetails`):** `FileIO.light.Memory` system
  collector = 1603 buffers × 1024 KB ≈ **1.6 GB RAM**; `FileIO.light+CPU.light` ≈ 3206 × 1 MB ≈
  **3.1 GB**; `GeneralProfile.light` ≈ 961 × 1 MB ≈ 1 GB. **The machine currently has only ~7.9 GB
  free physical RAM** (`systeminfo`) — a 3 GB in-RAM ring is risky and could itself perturb the
  measurement. → Use **`-filemode`** (buffers capped to 40×1 MB in file mode per built-in profile)
  or the custom `FontIO.wprp` (64×1 MB = 64 MB/collector). File mode writes to disk, so the ETL
  write adds disk load — put it on the **NVMe (C:)**, not the external USB HDD.
- **Disk layout (relevant to disk-I/O measurement):**
  - Disk 0 = `KPART512GBC2DVT`, **NVMe SSD** → hosts **C:** (NTFS, 463.9 GB, 110 GB free) and the
    Windows\Fonts dir. Font files live on fast NVMe.
  - Disk 1 = `ST2000DM006-2DM164`, **USB HDD** → hosts **S:** (1.86 TB, 96% used, ~78 GB free).
    This is where the workspace/report lives.
  - **Therefore: write the ETL to `C:\PerfLogs\...`, and expect font file I/O to land on NVMe.**
    Do NOT read/write the ETL to `S:` — the USB HDD would both slow the trace and be mistaken for
    font disk activity.
- **Expected ETL size:** short window (<5 s) with FileIO+CPU+DiskIO light and NO stacks →
  ~tens of MB. Adding `FileIO.verbose`/`-stackwalk` and `Filename`+per-op Kernel-File events →
  roughly 100–400 MB for a several-second capture (path strings + stacks dominate). Bound it with
  `-f bincirc -max 512` (circular, ≤512 MB) in logman, or `-compress` on `wpr -stop`, and use
  `-container`-free, single, short sessions. `-nb 64 512 -bs 1024` keeps RAM ≤ ~512 MB.
- **CPU overhead:** `SampledProfile` (1 ms default on 16 logical CPUs) + `CSwitch` + `HardFaults`
  is the standard WPR "light" load — typically low single-digit % aggregate on a modern 8-core
  during a short window; stacks (`FileRead/FileCreate/PagefaultHard`) add interrupt-level cost.
  Keep the window tight to the repro; do not leave the session running across unrelated workload.

---

## 6. Prerequisites & limitations (must-read before executing)

1. **Elevation required.** Kernel tracing needs Administrators or Performance Log Users. Current
   token is `takomi` / medium IL / neither group. Run WPR/logman from an elevated shell
   (`gsudo`, the `Administrator` account, or add `takomi` to Performance Log Users).
   This subagent did **not** test start (read-only); the token analysis is authoritative.
2. **No DirectWrite/FontCache ETW provider exists** → DWrite-internal work is inferred only from
   kernel file/memory/wait evidence (+ weak `Win32k Fonts`). Do not expect a DWrite event stream.
3. **Firefox ETW provider is conditional.** `Mozilla.FirefoxTraceLogger {c923f508-...}` is in
   xul.dll/source but was not registered in the static provider snapshot. **Verify live** before
   depending on it for T2/T4; if absent, correlate against the existing Gecko profiler JSON.
   Enabling it (`-p "Mozilla.FirefoxTraceLogger" 0x1 0x5`) triggers Firefox's ETW-enable callback
   and begins IPC-marker emission — a behavior change to the process under test; account for it.
4. **Analysis tooling gap.** No `wpa.exe`/`xperf.exe`; only `tracerpt.exe`. Either install the
   Windows Performance Toolkit (Windows SDK) on this host, or move the `.etl` to a machine with
   WPA. **WPA needs symbols** (ntoskrnl/dwrite from MS symbol server; xul/firefox PDB/breakpad from
   Mozilla) to attribute stacks; without them you only get module+offset. `tracerpt` CSV works
   without symbols for pure event-count / duration analysis.
5. **RAM headroom is tight** (~7.9 GB free) → avoid big memory-mode rings; prefer file mode on
   NVMe C: with capped buffers, or the 128 MB custom profile.
6. **Keep the trace window minimal and ETL on C:.** USB-HDD S: (workspace disk) must not carry the
   ETL write; font reads are on NVMe. A clean short capture is required for the disk-vs-fault vs
   wait discrimination in §5e.
7. **Read-only respected.** This assessment only ran `wpr -help/-status/-profiles/
   -profiledetails/-providers/-exportprofile`, `logman query/create-trace help`, `whoami`,
   `wevtutil gp`, `systeminfo`, `reg query`, `tasklist`, `Get-CimInstance`, and file/tool
   existence checks. No ETW session was started, no trace recorded, and no long-running command
   left active (one `dir C:\Windows\Fonts` enumeration hung >120 s and was stopped; not retried —
   font enumeration is not required for this feasibility answer).

---

## 7. Recommended one-shot procedure (for the operator, elevated)

```bat
:: 0. from an elevated cmd/pwsh; confirm the Firefox parent is the PID without -contentproc
::    (live example: parent 31756). Confirm provider registered if using IPCMarker path:
logman query providers "Mozilla.FirefoxTraceLogger"

:: 1. start bounded, file-mode, on NVMe C:, kernel + Win32k Fonts (+ Firefox provider if present)
wpr -start "S:\apps\llm\agentwork\.tmp\fontipc-loadcmaps-diagnostic\raw\FontIO.wprp!FontIO" ^
    -filemode -recordtempto C:\PerfLogs\fontio

:: 2. reproduce the cold-font T2->T4 window (same harness that produced profile-cold_live_*.json)

:: 3. stop + compress
wpr -stop C:\PerfLogs\fontio\font-init.etl "Firefox DWrite font init T2-T4" -compress

:: 4. (no WPA here) dump for scripted attribution
tracerpt C:\PerfLogs\fontio\font-init.etl -o C:\PerfLogs\fontio\font-init.csv -of CSV -lr
```

Then filter `font-init.csv` on `ThreadId==<parentGeckoMainTID>` AND `TimeStamp ∈ [T2,T4]`, and
bucket rows into Kernel-File Create/Read(+path) vs HardFault/VAMap vs CSwitch-Blocked-with-
no-I/O to answer §5e. If WPA is installed on another box, open the `.etl` there with
`ntdll/ntoskrnl/dwrite/xul/firefox` symbols for the stack-level view.

---

## Key file paths (absolute)

- Raw evidence dir: `S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic/raw/`
  - `logman-providers.txt` (1146 providers), `wpr-providers-installed.txt` (1038), `wpr-providers-utc.txt`
  - `wpr-profiles.txt`, `wpr-status.txt`, `wpr-help*.txt`
  - `provider-windows-kernel-trace.txt`, `provider-win32k.txt`, `provider-directcomposition.txt`
  - `builtin-FileIO-light-CPU-light-filemode.txt`, `builtin-CPU-verbose-FileIO-verbose-filemode.txt`,
    `builtin-GPU-light.txt`, `custom-FontIO-profile-details.txt`
  - `whoami-user.txt`, `whoami-groups.txt`, `whoami-priv.txt`
  - `GeneralProfile.light.wprp`, `GPU.light.wprp` (exported references)
  - **`FontIO.wprp`** — the validated custom profile for §5a
  - `ETWTools.h`, `ETWTools.cpp` — fetched Firefox ETW marker source (provider GUID evidence)
- Prior T2→T4 analysis (parent PIDs, durations): `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-transaction-table.md` and `phaseA-parent-correlation.json`
- IPC marker source in exact-REV corpus: `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/source/ipc/glue/MessageChannel.h` (`IPCMarker`, line ~771) and `ipc/glue/MessageChannel.cpp` (line 968)
- Firefox binaries probed: `C:/Program Files/Mozilla Firefox/firefox.exe` (v162.0), `.../xul.dll` (contains `Mozilla.FirefoxTraceLogger`)

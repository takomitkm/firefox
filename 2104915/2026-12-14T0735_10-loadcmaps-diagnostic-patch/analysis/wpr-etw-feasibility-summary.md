# WPR/ETW feasibility summary (from local probes)

Source: raw command output in `raw/` (WPR help/status/profiles/providers, logman provider enumeration, token/privilege inspection).

## Findings

- `wpr.exe` **present**: Microsoft Windows Performance Recorder 10.0.26100 (CoreSystem), state "WPR is not recording".
- Built-in WPR profiles include: `GeneralProfile`, `CPU`, `DiskIO`, `FileIO`, `Registry`, `Network`, `Heap`, `Pool`, `VirtualAllocation`, `GPU`, `Handle`, `Minifilter`, `ReferenceSet`, `ResidentSet`, `UTC`, among others. Both `.light` and `.verbose` variants are addressable (`wpr -profiles` output in `raw/wpr-profiles.txt`).
- **No `Microsoft-Windows-DirectWrite` ETW provider was found** by `logman query providers`. The closest match is `Microsoft-Windows-DirectComposition {C44219D0-F344-11DF-A5E2-B307DFD72085}` (composition, not DirectWrite). Therefore DWrite-internal activity can only be inferred from the profiler's `dwrite.dll` stacks plus I/O/fault/context-switch evidence, not from a DWrite provider.
- Current shell integrity is **Medium Mandatory Level** (`whoami /groups`), i.e. not elevated. Kernel File/Disk/Memory providers used by WPR typically require an elevated session; the plan must be run elevated.
- `wpa.exe`/`xperf.exe` are not on PATH. WPR can still record `.etl`; analysis can be done on a machine with WPA or via `tracerpt`/`wpaexporter` if available.

## Command plan (not executed)

Record a short, bounded trace around the capture:

```bat
rem elevated shell
wpr -start DiskIO.light -start FileIO.light -start CPU.light -filemode
rem start the instrumented Firefox --screenshot capture here (one page load, no BiDi)
wpr -stop C:\traces\fontinit-cold1.etl "FontInit cold1"
```

Explicit-provider alternative (admin, `logman`):

```bat
logman start FontInitTrace -p Microsoft-Windows-Kernel-Process 0x10 -p Microsoft-Windows-Kernel-File 0x10 -p Microsoft-Windows-Kernel-Disk 0x10 -p Microsoft-Windows-Kernel-Memory 0x1 -o C:\traces\fontinit.etl -ets
rem run capture
logman stop FontInitTrace -ets
```

## Attribution rules

- Attribute an I/O event to the parent only if PID/TID match the parent GeckoMain and the event timestamp falls inside the exact parent-marker T2→T4 window; timestamp overlap alone is insufficient.
- Disk read = Kernel-File/Disk with the font file path; page fault/mapping = Kernel-Memory hard-fault events without matching file read; DirectWrite internal wait = context-switch/wait with `dwrite.dll` stacks and no I/O; CPU-bound parsing = sampled CPU + profiler `threadCPUDelta`.
- Overhead control: use `.light` profiles, one short capture (3–5 s), no verbose stacks in ETW.

## Limitations

- No DirectWrite provider → cannot name DWrite-internal locks/caches directly.
- Requires elevation; not available in the current medium-IL shell.
- No trace was recorded in this investigation; no disk-I/O claim is made.
# DirectWrite blocking-stage attribution

## What the existing profile can establish

The aligned parent-clock windows contain 196 samples (tx3 dispatch delay), 64 samples (tx4 dispatch delay), and 24 samples (tx6 handler). Decoded native stacks (see `fontipc-path-b-investigation/analysis/p2-module-stacks.json`, `p2-deep-stacks.log`):

| Window | Samples | Parent CPU delta | Leaf modules | Gecko font frames |
|---|---:|---:|---|---|
| tx3 T2→T4 (197.125 ms) | 196 | 15.309 ms | `dwrite.dll` 102, `ucrtbase.dll` 81, `VCRUNTIME140.dll` 8, `ntdll.dll` 5 | `CreateFontFace` 166, `CopyFontTable` 27, `InitializeFamily` 3 |
| tx4 T2→T4 (64.029 ms) | 64 | 7.310 ms | `dwrite.dll` 32, `ucrtbase.dll` 23, `VCRUNTIME140.dll` 7, `win32u.dll` 1, `ntdll.dll` 1 | `CreateFontFace` 50, `CopyFontTable` 10, `InitializeFamily` 1 |
| tx6 T4→T8 (24.692 ms) | 24 | 2.606 ms | `ucrtbase.dll` 12, `dwrite.dll` 11, `ntdll.dll` 1 | `CreateFontFace` 24 |

Dominant repeated stack shape (63/196 samples in tx3):

```
ucrtbase.dll+0xedc03
  dwrite.dll+0x46144 <- dwrite.dll+0x45ee1 <- dwrite.dll+0x67ad9 <- dwrite.dll+0x678b3 <- dwrite.dll+0x674da
  dwrite.dll+0x16d62 <- dwrite.dll+0x16be4 <- dwrite.dll+0x165f7
  gfxDWriteFontEntry::CreateFontFace(...) [via DWriteFontFace creation path]
  gfxDWriteFontEntry::ReadCMAP → CopyFontTable → GetFontTableInternal
  gfxPlatformFontList::InitializeFamily(Family*, true)
  LoadCmapsRunnable::Run()
  NS_ProcessNextEvent / mozilla::ipc::MessagePump::Run
```

## Refined stage quantification (`analysis/directwrite-stage-quant.json`)

| Window | Samples | Stage | Leaf module | CPU |
|---|---:|---|---|---:|
| tx3 T2→T4 | 196 | `CreateFontFace` | dwrite.dll 101, ucrtbase.dll 63, ntdll.dll 2 | 6.16 + 3.03 + 1.27 ms |
| tx3 T2→T4 | 196 | `CopyFontTable`/`GetFontTableInternal` | ucrtbase.dll 18, VCRUNTIME140.dll 8, ntdll.dll 1 | 1.58 + 0.17 + 0.82 ms |
| tx4 T2→T4 | 64 | `CreateFontFace` | dwrite.dll 31, ucrtbase.dll 19 | 2.81 + 0.90 ms |
| tx4 T2→T4 | 64 | `CopyFontTable` | VCRUNTIME140.dll 6, ucrtbase.dll 4 | 0.04 + 0.34 ms |
| tx6 handler | 24 | `CreateFontFace` | ucrtbase.dll 12, dwrite.dll 11, ntdll.dll 1 | 0.57 + 1.04 + 0.99 ms |

Thus ~85% of tx3's delayed samples are `CreateFontFace`, ~14% `CopyFontTable`; tx4 ~78% `CreateFontFace`; tx6 100% `CreateFontFace`. CPU per sample is ~0.08 ms for dwrite.dll leaves — consistent with waiting, not computation.

## Conclusion: attribution by stage

- **Before entering DirectWrite:** no. Gecko frames (`InitializeFamily`, `ReadCMAP`, `CopyFontTable`, `CreateFontFace`) are present but are not the leaves; the leaves are in `dwrite.dll`/`ucrtbase.dll`.
- **Inside DirectWrite:** yes. 102/196 (tx3) and 32/64 (tx4) leaf samples are directly in `dwrite.dll` (unknown symbols); another 81/23 are in `ucrtbase.dll` called from dwrite.dll. The 8/7 `VCRUNTIME140.dll` leaves are memory/CRT helpers called from the same path.
- **Font-table retrieval:** yes, a specific subpath: `gfxDWriteFontEntry::CopyFontTable ← GetFontTableInternal ← ReadCMAP` with dwrite.dll leaves (18/196 tx3; 4–6/64 tx4). This is cmap table extraction from DirectWrite.
- **Cmap parsing/union construction:** not observed as a separate hot leaf; `gfxFontUtils::ReadCMAP` parsing CPU would appear as xul.dll frames, which are not the leaves here. Cannot exclude short parsing phases below sample resolution.
- **Font-face object creation:** yes, the largest group: stacks going through `gfxDWriteFontEntry::CreateFontFace`/`HasVariationsInternal` with dwrite.dll/ucrtbase.dll leaves (166/196 tx3, 50/64 tx4, 24/24 tx6).
- **DirectWrite internal synchronization / I/O / memory mapping:** unresolved. The low CPU (15.3 ms over 197 ms, ~7.8% busy) and leaf pattern in `ucrtbase.dll`/dwrite.dll look like blocking/waiting rather than sustained CPU, but the profiler cannot distinguish disk I/O, page fault, or internal lock waits.

**Conclusion:** the long wait is inside DirectWrite, most often during `IDWriteFontFace` creation and `CopyFontTable` (cmap table retrieval), not in Gecko cmap parsing and not clearly proven to be font-file disk I/O. It is OS/DirectWrite blocking with very low parent CPU.

## ETW/WPR trace plan (not executed)

Tooling check: `wpr.exe` is present at `C:/Windows/System32/wpr.exe`; `wpa.exe` and `xperf.exe` are not in PATH in this environment. A WPR/WPA workflow would be:

1. Record a kernel+user trace with providers: `Microsoft-Windows-Kernel-Process` (PID/TID), `Microsoft-Windows-Disk` / `Microsoft-Windows-Kernel-File` (file I/O), `Microsoft-Windows-Kernel-Memory` (hard faults / working set), `Microsoft-Windows-DirectWrite` if registered, `Microsoft-Windows-Kernel-CPU` / sampling, and `Microsoft-Windows-Kernel-EventTracing` for context switches (readyThread).
2. Start WPR immediately before the Firefox `--screenshot` process; stop on process exit. No external GitHub job needed.
3. Correlate by parent PID 8580-equivalent and its GeckoMain TID, and the exact wall-clock window corresponding to the parent IPC markers T2→T4.
4. For each I/O event require process+thread+time+operation+duration; only attribute to the parent if PID/TID match, not by timestamp overlap.
5. Decide: file read (DiskIO with path to font file), page fault (hard fault count without disk I/O), DirectWrite internal wait (context-switch wait with dwrite.dll stack, no I/O), or CPU-bound parsing (sampled DWrite/Gecko frames with high CPU).
6. Compare cold first process vs warm second process on same VM using the same trace to isolate OS font cache effects.

No ETW trace was recorded; do not claim file I/O as proven.

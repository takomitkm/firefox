# 2026-12-14T1058_11-stock-release-etw-capture

fontipc-2104915-etw: stock Firefox 162 Release ETW capture + diagnostic patch audit.

## What this session did

- Verified, at pinned revision `37cde210054934bf909a7b6bb83a4c3e51441d0f` (Firefox 162),
  the exact source path by which `IPCMarker` reaches ETW: `Mozilla.FirefoxTraceLogger`
  (`{c923f508-96e4-5515-e32c-7539d1b10504}`), `ETWMarkerGroup::Generic` (keyword `0x1`),
  gated by the `ipcmessages` profiler feature (auto-enabled by `MOZ_PROFILER_STARTUP`).
  Evidence in `evidence/REV_*`; `evidence/fetch-failures.txt` records the header paths
  that do **not** exist at that revision (negative evidence).
- Captured real stock FF162 ETW traces (custom WPR profile `scripts/FFIPC.wprp`:
  SystemProvider FileIO/HardFault/ReadyThread/CSwitch + the Firefox provider at
  Level 5 / keyword 0x1 + Win32k Fonts). Firefox ran as the normal Medium-IL user;
  only ETW control ran elevated. Positive run `pilot5` (261 MB ETL) + negative control
  `negctl` (136 MB ETL). Binary ETLs/decoded CSVs stay local; hashes in
  `analysis/raw-capture-manifest.json`.
- Decoded `pilot5`: 12 `PContent::Msg_InitializeFamily` markers = 6 transactions
  (0.714 / 2.919 / 8.218 / 1.780 / 12.275 / 19.202 ms; payload 100 ns ticks match the
  profiler dump exactly). During those windows the **parent** GeckoMain thread
  (PID 25436 / TID 30480) opens `C:\Windows\Fonts\*.ttf` files (tx2 Consolas, tx3
  9×Segoe, tx4 ArialBI/ARIBLK/Bahnschrift, tx5 29×Bahnschrift, tx6 13×Calibri) and
  takes file-backed hard faults inside tx2/tx3/tx6 — direct kernel evidence that the
  sync-IPC wait is spent in parent-side font I/O, not JS compilation. See
  `analysis/ipc-timeline-pilot5.json` + regenerated `analysis/*.txt`.
- **Negative-control caveat (recorded honestly):** `MOZ_PROFILER_STARTUP` auto-enables
  IPCMessages, so the "no ipcmessages" run was not a true negative; both runs show only
  the feature-independent IPDL StackMarkers, and the rich `IPCMarker` payload fields
  (seqno/otherPid/direction/…) never appeared in ETW output. The feature gate is
  established from source + config, not demonstrated end-to-end in ETW.
- Audited and fixed the diagnostic patch (v2): P0 nested-dispatch seqno (RAII
  `AutoDispatchContext`), P1 `childSendId` namespace, P1 child identity via
  `ChildID()`, P1 begin/end pairing (`create-face-end` on failure paths,
  `aggregate-begin` terminals, removed duplicate `publish-end`). Regenerated patch
  applies cleanly and reproduces the modified tree byte-for-byte
  (`analysis/patch-audit-verify.txt`: PATCH REPRODUCES MOD TREE).
- `patch-audit/mod-vs-v2.diff` documents the divergence between the two patch
  generations (`fontinit-diagnostic.patch` SHA-256 `397c9376…45e1c3`, 44,286 B, 42
  hunks vs `fontinit-diagnostic.v2.patch` SHA-256 `fa8640ee…bea5517`, 49,498 B, 40
  hunks); both plus the full modified tree and audit scripts are under `patch-audit/`.

## Deliverable

- `reports/LOADCMAPS-STOCK-RELEASE-ETW-CAPTURE-REPORT.md` — gate table (9 gates),
  exact-REV evidence, capture config + hashes, IPC timeline, per-transaction font-I/O
  and hard-fault table, patch audit, supported conclusions vs unknowns, perturbation
  notes, smallest next actions.

## Not included (intentionally, text-only convention)

Raw `.etl` files (136–261 MB), 10 GB tracerpt XML/CSV decodes, Firefox profile dirs,
screenshots. All are hashed in `analysis/raw-capture-manifest.json` and reproducible
via `scripts/capture_etw.py` + `scripts/parse_trace.py`/`scripts/parse_kernel.py`.

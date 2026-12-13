# Phase 1 — Original harness reconstruction

Original harness: `scripts/run_capture.py` (sha in evidence/hash-manifest.json). It used WebDriver BiDi:
- `session.new`
- `browsingContext.getTree` (retries)
- `browsingContext.navigate(..., wait:"none")`
- Poll loop every ~0.4s (`time.sleep(0.4)`) calling `script.evaluate` with an expression that returns readyState, Navigation Timing, paints, rows/parts/details/imgs/descendants counts, computed `contentVisibility`, `containIntrinsicSize`, and `wallrect` = `getBoundingClientRect()` on `#wall`. Each poll can trigger style/layout if dirty.
- Poll records: `timings-runr1.json`, nav_start_epoch 1797046696.240758.

Poll `perf.now` values around target IPC (5914.0468–6836.9573):
- 5438 / wall 5.541 — BEFORE
- 5863 / wall 5.968 — BEFORE
- **6306 / wall 6.424 — INSIDE**
- **6752 / wall 6.860 — INSIDE**
- 7179 / wall 7.281 — AFTER

Parent sample clusters during the IPC window map to:
- 5914.10–6096.91: Places/SQLite (`Statement::Execute`)
- 6100.06–6836.82: WebDriverBiDi `script.evaluate` stack (`Session.sys.mjs:520 execute`, `onPacket`, `WebSocketTransport.sys.mjs`, `SyncModuleLoader::StartFetch`, `StartupCache::GetBuffer`).

Missing timestamps (not fabricated):
- A: WebSocket message received time in parent.
- B: BiDi command dispatched time.
- C: browser-side module load begin/end.
- D: response send time for each `script.evaluate`.
- E: content send time for `InitializeFamily` beyond marker start.
- F: parent receive / handler entry / reply time (no parent-side IPDL marker found).

Available: poll wall-clock/perf.now, content-side IPC marker interval, parent sample clusters with ntdll waits.

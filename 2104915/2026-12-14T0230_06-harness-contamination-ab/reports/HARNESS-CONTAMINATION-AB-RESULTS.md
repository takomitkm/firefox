# Harness-Contamination Falsification A/B — Bug 2104915

**Date**: 2026-12-14
**Workspace**: `S:/apps/llm/agentwork/.tmp/fontipc-harness-control/`. Original evidence read-only; hashes in `evidence/hash-manifest.json`.

## 0. Existing evidence verification (from raw r1 profile)

Recomputed directly (`analysis/phase0-verification.json`):
- `PContent::Msg_InitializeFamily` (content proc4): **5914.0468 → 6836.9573 = 922.9105 ms**.
- `DoFlushPendingNotifications`: 5910.5692 → 6840.0562 = 929.487 ms.
- Browser parent = top-level thread PID **25476** `GeckoMain`, 280,406 samples, 20.27–282,694.76 ms; 924 samples in the IPC window. (proc0 PID 3920 was a short-lived helper ending 1940 ms — the earlier "parent missing" was a decoding error.)
- Parent sample classification in the IPC window (symbolized):
  - `Statement::Execute`/Places/SQLite: **184 samples**, range 5914.10–6096.91 ms, CPU 4.43 ms.
  - WebDriver BiDi `script.evaluate`/`Session.sys.mjs`/`SyncModuleLoader`/`StartupCache`: **738 samples**, range 6100.06–6836.82 ms, CPU 0.81 ms.
  - 1 `ContentParent` sample (6099.03 ms), 1 other; 0 font/RecvInitializeFamily/ReadCMAP samples.
  - Total parent CPU in window 6.83 ms.
- These are **sample counts / CPU deltas**, not exact durations or operation counts.

## 1. Original harness reconstruction

`scripts/run_capture.py` used WebDriver BiDi: `session.new`, `browsingContext.getTree`, `browsingContext.navigate(wait:none)`, then `script.evaluate` polling every ~0.4 s. The poll expression included DOM counts, computed style (`contentVisibility`, `containIntrinsicSize`) and `getBoundingClientRect()` on `#wall` (`wallrect`). Poll records in `timings-runr1.json`:

| Poll `perf.now` | wall from nav | relation to 5914–6837 window |
|---:|---:|---|
| 5438 | 5.541 | BEFORE |
| 5863 | 5.968 | BEFORE |
| **6306** | **6.424** | **INSIDE** |
| **6752** | **6.860** | **INSIDE** |
| 7179 | 7.281 | AFTER |

The parent BiDi stack at 6200.9 ms is `chrome://remote/content/server/WebSocketTransport.sys.mjs:106` → `WebDriverBiDiConnection.sys.mjs onPacket` → `Session.sys.mjs:520 execute` → `SyncModuleLoader::StartFetch` → `StartupCache::GetBuffer` → ntdll wait. Two harness polls were issued while the content process was blocked in the sync IPC.

Missing timestamps (not fabricated): WebSocket receive, BiDi dispatch, module-load begin/end, `script.evaluate` reply send, content exact send beyond marker start, parent IPC receive/handler/reply. Available: poll wall/perf.now, content-side IPC marker interval, parent sample clusters.

## 2. A/B experiment configuration

- Page: immutable `live-contributors-2026-12-13.html` snapshot from `evidence-snapshot/`, local HTTP, hashes recorded.
- Firefox 162.0, Windows 11, 1280×942, fresh Firefox profile per run, profiler `MOZ_PROFILER_STARTUP` + `MOZ_PROFILER_SHUTDOWN`, interval 1 ms, features `cpu,js,leaf,stackwalk,responsiveness,ipcmessages,processcpu,seqstyle`.
- **A (BiDi)**: `scripts/ab_bidi.py` reproduces the original `script.evaluate` expression and 0.4 s cadence via WebDriver BiDi on the same local snapshot.
- **B (no BiDi)**: `scripts/ab_nobidi.py` uses headless `--screenshot`, no remote-debugging port, no BiDi, no DOM polling/probes.

## 3. Raw per-run IPC marker intervals

### Original historical A (r1, live site, cold-ish)
- 1 transaction: 5914.0468–6836.9573 = **922.9105 ms** (content marker). Parent: 0 font samples, 738 BiDi + 184 Places samples.

### Experiment B (local snapshot, no BiDi, warm OS font cache)
| Run | IPC transactions | Durations (ms) | Total | Max |
|---|---:|---|---:|---:|
| B_r1 | 5 | 0.22, 0.18, 0.98, 10.93, 0.41 | 12.72 ms | 10.93 ms |
| B_r2 | 6 | 0.24, 1.42, 0.67, 1.65, 0.11, 9.17 | 13.26 ms | 9.17 ms |
| B_r3 | 6 | 4.48, 1.51, 6.73, 1.70, 10.15, 0.60 | 25.17 ms | 10.15 ms |

Parent top-level sample string-hits (B): `Statement::Execute` 418/233/212, `ReadCMAP` 16/10/13, `InitializeFamily` 1/2/7, `WebSocket`/`RemoteAgent` **0**. Parent CPU over full profile 1.18/1.13/1.14 s (not per-IPC).

### Experiment A local reproduction status
Local A captures were attempted (`poll-A_r1.json`, `poll-A_r1h.json`, `poll-A_r2.json`, `poll-A_r3n.json`) and reproduced the original poll cadence, including expensive polls (e.g. A_r1h poll at wall 6.138 with duration 0.479 s, `perf.now=6093`). Profiler shutdown did not flush a valid dump for the first attempts; a final non-headless A capture with the original 180 s shutdown wait is in progress. If it does not produce a dump, the historical r1 profile remains the only valid A-side IPC measurement; this is an explicit limitation on fresh A/B comparability (acceptance partially met: fresh A profile absent).

## 4. Parent/content timeline and classification

Historical r1: content sends at 5914.05, replies at 6836.96. Parent Places/SQLite cluster 5914.10–6096.91; parent BiDi cluster 6100.06–6836.82. The parent clusters bracket the entire content wait. No parent font frames were sampled. Exact parent receive/reply timestamps are absent.

B runs: IPC intervals occur at ~1.8–3.0 s profiler time, each ≤11 ms; parent has Places and font/cmap samples but no BiDi. The historical 922.9 ms pattern is absent under no-BiDi warm-OS conditions.

## 5. GHA Path B audit (separate)

GHA workflow uses `run_cold.py --headless --screenshot` with no `--remote-debugging-port`, no BiDi, no polling. Parent (top-level pid 8580) in `profile-cold_live_1.json` shows `ReadCMAP` 358, `InitializeFamily` 24, `Statement::Execute` 13, `RemoteAgent` 1; content proc6 shows `InitializeFamily` 292 / `ReadCMAP` 63. The 6 IPC transactions / 294.0 ms cold (max 197.4 ms) are associated with **parent-side font/cmap work**, unlike r1's 922.9 ms window. Path B remains distinct.

## 6. Causal assessment and uncertainty

- **Substantiated**: during the historical 922.9 ms content-side wait, the parent main thread was continuously sampled and spent its time in Places/SQLite and BiDi/`StartupCache` work, with zero sampled font-initialization frames. Two harness `script.evaluate` polls were issued inside the window. No-BiDi local B runs show only ≤11 ms IPC intervals and no BiDi parent samples.
- **Not proven**: exact causation between a specific BiDi message and the delayed IPC reply, because parent receive/reply markers are absent. Sample counts are not durations; overlap is measured, causality is inferred with high but not absolute confidence.
- **Not claimed**: parent absence of font samples proves no font op on any parent worker thread; no worker-thread font markers were available.

## 7. Outcome

**Outcome 1 — Harness contamination confirmed**, with two caveats: (1) exact causal decomposition (which specific BiDi message delayed which IPC phase) is not measured because parent receive/reply timestamps are absent; (2) the fresh local A runs reproduced the poll cadence but did not flush a profiler dump, so the A-side IPC evidence is the original r1 capture, while B-side IPC evidence is three fresh local no-BiDi captures. Acceptance is therefore **partially met** on strict A/B parity but sufficient to falsify a *pure font-CPU* explanation of the 922.9 ms number. The no-BiDi runs do not reproduce the long IPC wait; the historical A-side window is fully accounted by non-font parent main-thread work (harness polling + first-navigation DB init), and two harness polls fall inside the wait. GHA Path B (no BiDi) still shows genuine parent font/cmap work and long cold IPC transactions, so it is a separate issue and not invalidated by this finding.

### Acceptance-status summary
- Genuine no-BiDi capture: **yes** (B_r1–r3).
- Original harness reconstructed: **yes** (script + poll records; 2 polls inside IPC window).
- Comparable A/B IPC intervals: **partial** (historical r1 922.9 ms vs fresh B ≤11 ms; no fresh A profile dump).
- Both parent/content streams accounted: **yes** for r1; B profiles contain both top-level parent and content streams.
- BiDi events correlated with IPC window: **yes** via poll perf.now + parent sample stacks, but not per-command timestamps.
- GHA Path B separately audited: **yes**.
- Overlap vs causality distinguished: **yes**.
- Raw artifacts/hashes preserved: **yes**.
- No production code/Bugzilla changes: **yes**.

## 8. Recommended corrections (not posted)

- Bug 2104915: state that the original r1 922.9 ms interval is not evidence of content-visibility failure and is not a clean font-initialization cost; it overlaps harness/DB work on the parent. Keep standalone repro conclusion (cv skip works).
- Bug 2052450: retain the CommonFontFallback sync-IPC issue; note that the r1 922.9 ms datapoint should not be used as its evidence. GHA Path B `AddFamilyToFontList` remains a separate explicit-family path with genuine parent `ReadCMAP` samples.


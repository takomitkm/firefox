# Parent-Side 922.9 ms Attribution — P0/P1/P2 Findings

**Date**: 2026-12-14
**Workspace**: `S:/apps/llm/agentwork/.tmp/fontipc-parent-investigation/` (isolated; original evidence untouched; hashes in `evidence/hash-manifest.json`).
**Target**: original r1 live-page profile `profile-runr1.json` (sha256 prefix `c0f5113ab2448d07`), Firefox 162, `PContent::Msg_InitializeFamily` marker **5914.05 → 6836.96 ms = 922.91 ms**.

## A. Executive finding

**The parent-side work during the 922.9 ms is now observable, and it is NOT font initialization.** The earlier "parent samples stop at ~1940 ms" was a **workspace-parsing error**: proc0 (PID 3920) was a short-lived helper whose profiler stream really ended at 1946 ms, but the actual browser parent is **PID 25476**, present in the profile's **top-level `d["threads"]`**, with 280,406 GeckoMain samples spanning 20–282,694 ms. Symbolizing the parent GeckoMain during 5914–6837 ms shows **924 samples, 6.8 ms CPU**, with 738 samples in the **WebDriver BiDi `script.evaluate` / `StartupCache::GetBuffer` / ntdll wait** path and 184 samples in **fresh-profile Places/SQLite bookmark-root initialization during the page's `OnStartRequest`**. **Zero parent samples** contain `RecvInitializeFamily`, `InitializeFamily`, `gfxPlatformFontList`, DirectWrite, `ReadCMAP`, or `AddFaces`. The 922.9 ms content-side wait therefore **overlapped** parent main-thread harness/DB I/O; the parent did not perform font work in the sampled window. This is a measured attribution of parent activity, but the exact IPC receive/reply timestamps are absent, so causation (parent work *delaying* the reply versus merely overlapping the wait) is not fully isolated. The original r1 922.9 ms figure must not be used as a pure font-IPC cost.

## B. Source-verified call graph (brief; details in prior reports)

- Content sender (verified earlier): `gfxFontGroup::FindFontForChar → SearchAllFontsForChar → Family::SearchAllFontsForChar (SharedFontList.cpp:510) → gfxPlatformFontList::InitializeFamily(Family*,bool) (gfxTextRun.cpp/ gfxPlatformFontList.cpp:1962) → SendInitializeFamily` — IPDL `sync InitializeFamily(generation, index, bool aLoadCmaps)` at `PContent.ipdl:1544` (no returns; parent writes Face/cmap records into SharedFontList shmem; parent receiver `ContentParent::RecvInitializeFamily` at `ContentParent.cpp:5732`, leading to `gfxPlatformFontList::InitializeFamily(uint32,uint32,bool)` at `gfxPlatformFontList.cpp:3207`).
- **Runtime finding supersedes the inference**: during this specific r1 transaction the parent never appears in the receiver path in sampled parent stacks. The reply delay is attributed to non-font parent main-thread work instead. (Source path remains correct for the general mechanism.)

## C. Parent profiler availability diagnosis

| Process | Role | Where stored | Samples | Stream end |
|---|---|---|---:|---:|
| PID 3920 (`d["processes"][0]`) | short-lived helper | `processes[]` | 1,923 | **1946.66 ms** (`profilingEndTime=shutdownTime`) |
| PID 25476 | **browser parent** | **top-level `d["threads"]`** | 280,406 (GeckoMain) | 282,694 ms |

The prior investigation only inspected `d["processes"]`, concluded "parent samples stop at 1940 ms", and treated the parent as invisible. That is a **decoding mistake**: Gecko puts the root process in top-level `threads`, not in `processes`. Evidence: `d["profilingLog"]` controller PID 25476 has 95 active buffer updates through 276,648 ms; PID 3920 appears once with value 0 at TS 0; top-level thread 0 is PID 25476 `GeckoMain`, 280,406 samples. Parent PID 25476 fully covers the 5914–6837 ms window.

## D. Transaction timing table (parent-side)

Exact raw marker intervals (recalculated once from raw profile):
- `DoFlushPendingNotifications` (proc4): 5910.5692 → 6840.0562 = **929.487 ms**
- `PContent::Msg_InitializeFamily` (proc4): 5914.05 → 6836.96 = **922.91 ms**

| Phase | Start | End | Duration | Evidence |
|---|---:|---:|---:|---|
| Content-side IPC marker | 5914.05 | 6836.96 | 922.91 ms | proc4 IPC marker pair |
| Parent main-thread samples in window | 5914 | 6837 | 924 samples | top-level thread 0 (PID 25476) |
| Parent CPU in window | — | — | **6.8 ms** | `threadCPUDelta` sum 6,825,996 ns |
| Parent in Places/SQLite `Statement::Execute` / `EnsureBookmarkRoots` / `VisitURI` | ~5914 | ~6100 | **184 samples (~200 ms)** | `parent-classification.txt`, sample stacks |
| Parent in WebDriverBiDi `script.evaluate` → `SyncModuleLoader::StartFetch` → `StartupCache::GetBuffer` → ntdll wait | ~6100 | 6837 | **738 samples (~738 ms)** | `parent-classification.txt`, sample stacks |
| Parent in `RecvInitializeFamily` / font init / DirectWrite / cmap | — | — | **0 samples** | symbol table check: 0 hits for all such symbols |
| Font initialization / DirectWrite / cmap / shared-list publication | N/A | N/A | N/A | not observed on parent during this transaction |
| Unexplained remainder | — | — | ~0 (classification covers 922 of 924 samples; 2 other) | — |

**Reconciliation**: 922.91 ms wall ≈ 184 samples DB/Pages work + 738 samples BiDi module-cache wait + 2 samples other; all are parent main-thread states with negligible CPU (mostly ntdll waits / I/O). The parent did not spend the 922.9 ms doing font-family initialization CPU work.

## E. Cold/warm matrix

This report is about the original r1 transaction; the cold/warm distinction is handled by the preserved GHA matrix (`gha-results/49125630223/`): live cold 6 IPC transactions / 294.0 ms total (max 197.4 ms), warm 6/5 / 4.6/4.3 ms; repro 1 / 2.0 ms. Those are **different transactions (Path B, explicit `AddFamilyToFontList`)** and are kept separate from r1 Path A per the task. They do not change the r1 parent attribution above.

## F. Hypothesis assessment (Phase VII mapping)

| Hypothesis | Status | Evidence / confidence |
|---|---|---|
| A DirectWrite enumeration dominates | **Falsified for r1 transaction** | 0 parent samples with DirectWrite/font symbols; parent stacks are Places/SQLite and BiDi startup-cache waits |
| B Font-file I/O dominates | **Falsified for r1 transaction** | Parent I/O samples are SQLite/Places and JS module cache (`StartupCache::GetBuffer`), not font files; no font-stack samples |
| C cmap loading dominates | **Falsified for r1 transaction** | 0 `ReadCMAP`/`AddFaces`/`gfxPlatformFontList` samples in parent; content `aLoadCmaps=true` is source-level intent but parent work not observed |
| D Lock contention/shared-list serialization | **Falsified for r1 transaction** | No font/shared-list stacks or locks in parent; observed waits are ntdll under SQLite/module-loader |
| E IPC dispatch/scheduling delay | **Partially confirmed** | Parent sampled continuously (50/50 ms), but in non-font main-thread work; reply was not dispatched through font handler during sampled window. Exact receive timestamp unavailable (no parent-side IPC marker for this message) |
| F Other process/system contention | **Strongly supported** | Harness BiDi `script.evaluate` polling (738 samples) + fresh-profile Places DB init (184 samples) occupy the parent; this is measurement-induced/system-level, not font work |

## G. Reproduce

1. Read original profile read-only: `S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/profile-runr1.json`.
2. `python -I scripts/p0_parent_samples.py` — shows parent PID 25476 in top-level threads.
3. `python -I scripts/p0_symbolize_parent.py` — symbolizes top-level thread 0 during 5914–6837 ms via Mozilla symbolication API v5 through proxy 127.0.0.1:7897.
4. `python -I scripts/p0_classify_parent.py` — produces `analysis/parent-classification.txt` (184 Statement::Execute / 738 WebSocket / 1 ContentParent / 1 MessagePump).
5. Marker recalculation: filter proc4 markers named `PContent::Msg_InitializeFamily` (phase 2 start 5914.05, phase 3 end 6836.96) and `DoFlushPendingNotifications` interval-type >500 ms (5910.5692–6840.0562).

## H. Evidence files

`evidence/hash-manifest.json`, `analysis/parent-9229-sym.json`, `analysis/parent-classification.txt`, `analysis/process-streams.txt`, `scripts/p0_*.py`. Original profiles/scripts untouched.

## I. Final disposition

**3 — IPC delay localized to dispatch/scheduling or another non-font subsystem** (high confidence on localization, moderate on exact causal split). Direct evidence: parent top-level thread samples fully cover the interval; no font receiver work; the wait overlaps harness BiDi module-cache loading and Places DB I/O. The missing parent-side IPC receive timestamp prevents a definitive causal decomposition. **No Gecko patch investigation is justified for the r1 922.9 ms number as a font bug.** The separate GHA Path B (explicit `AddFamilyToFontList`, cold 197 ms transactions) remains a real but distinct cold-font IPC phenomenon already reconciled with Bug 2052450; that path is not the 922.9 ms r1 transaction.

## Smallest next experiment (if further certainty required)

Capture a **no-BiDi** r1-equivalent load (e.g. headless `--screenshot` + `MOZ_PROFILER_SHUTDOWN`, as used in GHA) on the live snapshot with a fresh profile, and verify whether a single 922.9 ms transaction/Places+BiDi pattern disappears. This isolates harness contamination from genuine cold-font IPC without building Gecko.

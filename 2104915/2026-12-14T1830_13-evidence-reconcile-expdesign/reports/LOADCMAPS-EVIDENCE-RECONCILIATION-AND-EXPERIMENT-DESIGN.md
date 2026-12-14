# LOADCMAPS-EVIDENCE-RECONCILIATION-AND-EXPERIMENT-DESIGN.md

Bug 2104915 — reconcile the latest evidence (Bugzilla **Comment #5**, authoritative)
against every prior capture, correct the reports' attribution, and design the
experiment that can actually decide the open question.

**Scope discipline (observed this session):** no push, no GHA dispatch, no
`mach build`, no school-machine access, no Bugzilla write, no overwrite of any
original ETL / profiler JSON / historical patch / past-report raw data. New files
only; two prior reports amended with correction banners (not rewritten silently).
Bugzilla comments fetched read-only to `evidence/bug2104915-comments.json`.

---

## 0. The single most important correction

There are **three distinct slow captures, each with its OWN parent-side story**, and
prior reports (including my own ETW session) blurred them. `Comment #5` (the
submitter's authoritative latest correction) is specifically about **r1**; it does
**not** speak to the separate no-BiDi GHA capture. Reconciled:

| run | parent PID | page | OS font cache | BiDi polls in window | long IPC | **parent inside the long window** |
|---|---|---|---|---|---|---|
| **r1** (original, live site) | **25476** | live `usemagpie.ai` | cold-ish | **YES** (2 polls) | **922.91 ms** | **0 font** — 184 Places/SQLite + 738 BiDi samples, 6.83 ms CPU |
| **GHA cold** (path B) | **8580** | `live-contributors-2026-12-13.html` (`c34aadb5…`) | cold CI VM | **NO** | 294 ms (6 tx, max 197.4) | **font** — `LoadCmapsRunnable::Run()` head-of-line blocks sync dispatch; 196/196 TX3 samples, 96.2% across 9 captures (session-09, clock-corrected) |
| **pilot5** (my ETW) | **25436** | same `c34aadb5…` | **warm** | NO | ≤19.2 ms | 9 `.ttf` + 1 DWrite.dll faults, but run already fast |

Corrected take-aways, each at its own level:

- **r1's 922.91 ms is OBSERVED; its cause is NOT parent font init.** Parent sampled 924×
  in-window: Places/SQLite + BiDi, zero font. Comment #5 says it does not establish the
  parent spent 922.91 ms on font/cmap, and two harness `script.evaluate` polls land inside.
  → **harness contamination strongly suspected, exact causal split not measured** (parent
  IPC receive/reply timestamps absent).
- **GHA cold (path B) is the OPPOSITE parent picture, and it is the current "real font
  cost" evidence.** The `AddFamilyToFontList` (explicit CSS family) sync IPC sits in the
  parent main-thread **queue** behind a running `LoadCmapsRunnable::Run()` (a parent-only
  `IdleRunnable` doing DirectWrite cmap work for a *different* family, with the
  run-to-completion message loop preventing the queued sync task from dispatching until
  `Run()` returns). Session-09 measured **96.2% of dispatch delay inside `Run()` across 9
  captures**; the earlier path-b claim "0 font frames / parent JS-compile" was the
  **superseded clock-unaligned read** (it compared content-clock windows to parent-clock
  samples with the ~1090 ms offset — session 09 §H lists this as a known error). Handler
  time after the endpoint is ~0; the delay is **dispatch-scheduling**, driven by an
  in-flight font task.
- **So the honest state:** the GHA path **does** support a real parent-font-init cost
  (head-of-line blocking of the sync IPC), but it (a) is the explicit-CSS-family path, not
  r1's glyph-fallback path; (b) its stall *mechanism* (disk read vs page-fault/mapping vs
  internal DirectWrite wait) is **unresolved** (session-09 §I.4); (c) it was measured on a
  CI VM whose cache-coldness was not independently controlled; (d) family *identity* is
  unmeasured (no index/name in any archived profile).
- **pilot5's font faults are real but on a warm ≤19 ms run** → they prove layer 1–3 only.
- **Standalone `repro.html` reproduces neither** long stall (2.0/4.3/0.3 ms).
- **content-visibility:auto diagnosis is WITHDRAWN** (Comment #2); must not return.

Net: **the question "is there a real cold font-init cost, and does it explain the headline
numbers" is now split**: GHA path B says *yes for the explicit-CSS-family dispatch delay*
(high confidence, mechanism open); r1 says *probably harness, not font*; and **no capture
has run the r1 fallback path under cold-OS-cache + no-BiDi**, which is what §4 targets.

---

## 1. Numeric provenance (resolve the 16 / 9 / 38 / 19 discrepancy)

These four numbers looked contradictory because three different metrics were mixed.
Canonical values below come from `reports/hardfault-fileobject-mapping.csv` and
`etl/dp5-kernel3/hardfault.csv` (single run = pilot5, warm):

| number | what it actually is | value |
|---|---|---|
| parent-GM hard faults, **strictly inside** the 6 tx windows | canonical "in-window" parent count | **10** |
| — of which `.ttf` font-**data** | canonical parent font faults | **9** |
| — of which `DWrite.dll` (code image) | must NOT be counted as a font fault | **1** |
| parent-GM hard faults, **±100 ms** of the block | padded window | **19** |
| parent-GM hard faults, **whole capture** | total, mostly outside the block | **197** |
| content-GM hard faults, whole capture | | **0** |
| all in-window hard faults (parent **25436** + child **11248**) | | **41** (10 + 31 child) |
| **16** | *ReadyThread* parent-GM count in tx3 — a scheduling metric, NOT a fault count | — |
| **9** (the *other* one) | *Create/Open event* count "9 Segoe UI variants" in old §5 — an event count, coincidentally equal to the parent font-fault count | — |
| **38** | superseded loose substring classifier from the *first* pass (matched dwrite/pagefile/extra before the font-data vs code vs child split); replaced by the refined 10 (9+1) | — |
| distinct HardFault FileObjects / resolved via FileRundown / via Create | | 552 / **551** / **0** |
| unique parent `.ttf` basenames | consolai/z, segoeuil/isl, calibrili/i/i/z, seguisym | **9** |
| font Create/Open events trace-wide | | 1,423 |

The Create∩HardFault = 0 is *not* a contradiction of the mapping: the faulted font
files were **section-mapped before capture started**, so they have no live `Create`
event in the trace — only the capture-time `FileRundown` names them. That is exactly
the link the prior pass (keyed on opcode names that omitted `FileRundown`) was missing.

---

## 2. The four evidence layers (must not collapse)

For the "font I/O caused the stall" claim, four propositions are independent:

1. **FileObject → file path mapping** — **PROVEN** (551/552 via FileRundown).
2. **HardFault events occurred on the parent during the window** — **PROVEN** (10, 9 on `.ttf`).
3. **Those faults overlap specific sync-IPC transactions** — **PROVEN** (tx2/tx3/tx6).
4. **Those faults CAUSED the parent's delayed IPC reply** — **NOT ESTABLISHED**.

(4) fails to follow from (1–3) because:
- **No CSwitch was captured** (0 events) → no wait-reason / run-delay data → cannot
  say the thread was blocked *on* the fault rather than merely executing it.
- **No Read/Write completion times** → kernel stores IRP as `Irp` on Read/Write but
  `IrpPtr` on OperationEnd; measured intersection = 0, so file-read service time is
  unmeasured. A page fault hitting the **OS file cache** (not disk) can be sub-µs.
- **The pilot5 run was warm and already fast** (≤19.2 ms) → the faults demonstrably did NOT
  produce a stall here; they are cheap cache-resident faults.
- The GHA cold capture *does* show in-window font head-of-line (session-09), but that is
  a **separate run** with a **separate mechanism attribution** (§3): the dispatch delay is
  the sync task queued behind a *different* family's `LoadCmapsRunnable::Run()`, and whether
  that `Run()` is stalled on disk reads, page-faults, or an internal DirectWrite wait is
  **unresolved** (session-09 §I.4). So pilot5's faults still don't *prove* layer 4.

So (1–3) being true does not let us write (4) from pilot5 alone; layer 4 needs the GHA cold
capture + CSwitch or a patched build.

---

## 3. What is genuinely PROVEN / OBSERVED vs the rest

**PROVEN (direct, self-contained):**
- r1 content had a **922.91 ms** single sync `Msg_InitializeFamily` wait; parent (25476)
  sampled 924× in-window: 184 Places/SQLite + 738 BiDi + 0 font, CPU-delta 6.83 ms.
- **GHA cold (8580, path B): the sync dispatch delay is a font head-of-line (for the
  long-dispatch transactions).** 6 tx / 294 ms / max 197.4 ms; for TX3, **196/196
  parent-GeckoMain samples inside the (clock-corrected, parent-local) T2→T4 dispatch
  window are inside `LoadCmapsRunnable::Run()`** — DirectWrite cmap work on a *different*
  family that blocks the run-to-completion message loop from dispatching the queued sync
  task. For the dispatch-dominated transactions the post-endpoint **handler** time is
  near-zero (TX3 0.032 ms, TX4 0.004 ms), but **TX6 is handler-dominated** (0.391 ms
  dispatch, 24.692 ms handler) — i.e. some transactions actually block *inside* the
  handler, others wait in the queue. Reproduced **96.2% (400/416 samples) across 9
  captures** (session-09). The earlier path-b "0 font frames / parent JS-compile" read was
  the **superseded unaligned-clock** analysis (session-09 §H).
- pilot5 (25436, warm): FileObject→font-path mapping; 9 parent `.ttf` + 1 DWrite.dll
  faults in windows; ≤19.2 ms max IPC.
- ETW header↔payload clock is a constant-offset mapping (≤0.9 µs drift).
- Provider registers + emits; negctl is a valid ipcmessages-negative; no rich
  IPCMarker payload surfaces in this WPR decode (but 8,599 do in the JSON).

**OBSERVED (measured, not fully causal):** the GHA dispatch delay is *co-located with*
`LoadCmapsRunnable::Run()`; whether that runnable is stalled on **disk read vs page
fault/mapping vs internal DirectWrite wait** is **unresolved** (session-09 §I.4) — the
"font I/O" leaf of causality is not yet pinned.

**STRONGLY SUSPECTED, NOT PROVEN:** the BiDi harness amplified/produced most of r1's
922.91 ms (2 polls inside; no-BiDi ≤11 ms). Missing piece: parent IPC receive/reply
timestamps to split dispatch-queue vs font on the r1 side specifically.

**NOT VERIFIED:** (a) that the r1 *glyph-fallback* path under cold-OS-cache + no-BiDi
reproduces a long font stall (never run; the GHA cold evidence is the *explicit-CSS*
path); (b) familyIndex→family→CSS-declaration mapping; (c) whether Magpie's CSS order is
suboptimal; (d) DWrite-internal lock / FontCache ALPC (no such provider / CSwitch).

**NOT RUN:** C++ compile, GHA, cold×BiDi matrix, CSwitch capture, patched-build run.

**WITHDRAWN:** content-visibility:auto not being honored.

---

## 4. Decisive experiment design — cold/warm × BiDi/no-BiDi

**Three sub-questions, in priority order:**
1. Does the **r1 fallback path** (`FindFontForChar→SearchAllFontsForChar→InitializeFamily(…,true)`)
   under **cold-OS-cache + no-BiDi** reproduce a long stall, or is r1's 922.91 ms
   harness/parent-busy only? (GHA already shows a font head-of-line on the *other* path.)
2. When `LoadCmapsRunnable::Run()` blocks the sync dispatch (already shown on GHA), what is
   the **leaf** — disk read, page-fault/mapping, or internal DirectWrite wait? This needs
   **CSwitch** (missing in pilot5) or the patched build's wait reasons; that distinction
   drives whether an OS-cache fix, an I/O prefetch, or a DWrite-internal change is right.
3. Is the 294 ms reproducible across **truly cold VMs** or was one cache state lucky?

### 4.1 Two orthogonal "cold" axes (must not conflate)
- **profile-cold** = fresh Firefox profile (new `--profile <empty dir>`) → forces
  Places/DB init, extension compat, first-run work. (Reproduces r1's Places burst.)
- **OS-file-cache-cold** = Windows System File Cache empty so `C:\Windows\Fonts\*.ttf`
  must come from **disk**, not cache. This is the axis the ETW/pilot5 run did NOT
  control (warm) and the only one that could make font faults expensive. The GHA cold runs
  likely had cold OS cache by construction (clean CI VM), but it was **not independently
  measured**, which is a real caveat — session-09 §I.6 says the mechanism reproduces in 8
  other captures but magnitudes differ with cache warmth.

### 4.2 Cache states × BiDi matrix (≥3 reps each)

Both paths must be run; use the **same page snapshot** (which exercises both:
`live-contributors-2026-12-13.html` has `code/pre/.mono` triggering the mono stack and long
CJK/emoji text triggering the fallback stack — or split them by adding a fallback-heavy
variant if needed).

| Case | profile | OS file cache | BiDi polling (≈400 ms `script.evaluate` + `getBoundingClientRect`/computed-style, as r1) | reps |
|---|---|---|---|---|
| **A** | cold | **cold** | **disabled** (no remote port, no session) | ≥3 |
| **B** | cold | **cold** | connected, **no polling** | ≥3 |
| **C** | cold | **cold** | **polling at 400 ms** (r1 cadence) | ≥3 |
| **D** | warm | warm | disabled | ≥3 |
| **E** | warm | warm | polling (r1) | ≥3 |
| (control) | cold | cold | disabled, **stock** (no patch) | ≥3 |

Same Firefox 162 revision `935724ec422`, same Windows host, same **pinned** page
snapshot `live-contributors-2026-12-13.html` (sha `c34aadb5…`) — never the live URL.
A is the key cell: **for the r1 fallback path**, if a real cold font stall exists it must
show here. If A ≈ D on the fallback path, r1's number is harness/parent-busy, not font.
The `LoadCmapsRunnable` head-of-line leaf (question 2) needs a companion run with
**CSwitch actually captured** or a **patched build**.

### 4.3 How to make each axis cold *without* destructive side effects
- **profile-cold:** `--profile <mktemp>`; no shared state; safe.
- **OS-file-cache-cold (needs elevation; propose, do NOT run under §7):** the correct
  primitive is `EmptySystemFileCache()` via a tiny elevated helper (SetProcessWorkingSetSizeEx
  + `ntdll!NtSetSystemInformation`/`EmptySystemFileCache`), or the Sysinternals
  `RAMMap -ef` (empty standby/modified page cache). **Not** `fsutil file` / disk ops.
  - **permission:** admin/`SeProfileSingleProcessPrivilege`; runs *outside* Firefox.
  - **risk:** transient (whole-system) perf dip for seconds; makes other apps re-read
    files; **does not delete or modify any file**. Non-destructive but system-wide →
    must be user-approved (this touches the machine beyond the workspace).
  - **reproducibility:** run immediately before each Firefox launch; verify with a
    control read of a known `.ttf` size from `FileRundown`/`Read` first-hit faults.
  - Alternative that avoids system-wide cache flush: boot a **clean VM** (GHA self-hosted
    or the school VM) with cold cache by construction — same approach the GHA cold runs
    used. Preferred if a runner is available; still §8 gated.

### 4.4 Measurement rules (kill the sample-vs-count and warm-vs-cold errors)
- **IPC transaction count ≠ sample count.** Report N transactions (pair phase-2/phase-3
  `Msg_InitializeFamily`) *and* separately the sample hits; never present 923 samples
  as 923 calls.
- **Sync IPC wall duration** from the marker pair (ETW header SystemTime; both procs).
- **CPU time** split per side from `processcpu`/`stackwalk`; do not equate CPU-ms to
  wall-ms (r1 parent: 6.83 ms CPU inside 922.91 ms wall = mostly *blocked*).
- **External collection only:** WPR/ETW (kernel FileIO + HardFault + **CSwitch** this
  time) + `MOZ_PROFILER_STARTUP`/`MOZ_PROFILER_SHUTDOWN`. **No** page-side
  `script.evaluate`/`getBoundingClientRect`/computed-style probes — those ARE the
  independent variable (BiDi arm) and must never be used to *measure*.
- Capture **parent AND content** processes; correlate on ETW header SystemTime
  (single session clock), not profiler-relative times.
- Add **CSwitch** to the WPR keyword set and verify ≥1 event lands (the pilot5 WPRP
  requested CSwitch but got 0 — must confirm the keyword actually emits, or use a
  real-time consumer / `wpr -start` profile that forces it; if still 0, fall back to
  the patched build's profiler which records wait reasons natively).

### 4.5 Decisiveness / interpretation matrix

| observation | interpretation |
|---|---|
| **A ≈ D** on the same host, cold vs warm cache | OS file cache warmth does NOT drive the IPC duration. GHA cold 197 ms and pilot5 warm 19 ms would then be explained by other differences (page JS state, first-run work, machine), not by font file disk reads. Combined with the GHA `LoadCmapsRunnable` HOL already observed, the leaf is likely internal DWrite wait or CPU-bound cmap parse, not disk. |
| **A ≫ D** (and C ≈ A) | Cold OS file cache *does* drive the sync IPC; harness is not required. Font-file disk-read path is the leaf. |
| **C ≫ A**, C ≈ r1 | BiDi harness is the primary amplifier of r1 specifically; cold font cost is small in isolation. |
| Case A shows parent font faults inside long IPC **and** CSwitch wait-reason = page-in/disk | **Finally establishes layer-4 causality for cold start** (disk-read of font pages delays the sync IPC reply). |
| Case A shows long IPC, parent in `LoadCmapsRunnable::Run()` on the *same* family, but **CSwitch wait-reason ≠ page-in/disk** | Head-of-line is font work but the cost is CPU (cmap parse) or internal DWrite sync, not I/O → different optimization target. |
| Case A ≈ B1/B2/B3 (≤11 ms) despite cold cache | The r1-fallback path *itself* is cheap; r1's 922.91 ms is entirely harness/parent-busy → **E wins**. |

The three decisive cuts are (a) cold-vs-warm on the same host, (b) BiDi-vs-no-BiDi,
and (c) CSwitch wait-reason for the parent while the child is blocked. Any one of
them alone leaves the other hypotheses live.

---

## 5. v3 marker coverage audit for the next round

Does the existing **v3** diagnostic patch let the next run trace the 8 required joins?
(Fields confirmed in `patch-tree/v3/…`, this session.)

| need | v3 marker + fields | covered? |
|---|---|---|
| channel | `chan=` on ipc recv/dispatch/reply/task-post/task-run; handler carries `chan` | **YES** (LossyNarrowChannelId, 64-bit xor-fold) |
| generation | init-begin/end `gen=`; recv `gen=`; op `gen=` | **YES** |
| familyIndex | init-begin/end `idx=`; recv `idx=`; op `idx=`; task `idx/cur=` | **YES** |
| aLoadCmaps | recv `loadcmaps=`; init `loadcmaps=`; op `v1` in some | **YES** |
| IPC send time | child `sync-send-begin`/`-return` (childSendId); + rich IPC marker `direction=sending` in profiler JSON | **YES** |
| parent receive time | `ipc recv seq chan type sync side` | **YES** |
| parent reply time | `ipc reply seq chan xid` | **YES** |
| content receive/release time | content-side `ipc recv`(eReceiving) + `ipc dispatch`; sync return unblocks after reply | **YES** (via rich IPC markers w/ seqno+chan, patched build) |
| family identity (key/name) | init-begin/end carry `key=`/`name=` (guarded by `profiler_is_collecting_markers`) | **YES** |
| which caller path (fallback vs explicit) | NOT directly tagged — inferred from the content JS stack (`FindFontForChar` vs `AddFamilyToFontList`); v3 doesn't stamp the caller | **PARTIAL** — add a 1-field `initiator=` enum at the two known send sites if this must be explicit |

**Minimal-increment gap (only if needed, do not widen scope):** v3 does not put a
`caller-path` tag (`fallback` vs `cssFamily`) on `sync-send-begin`. The two call sites
are distinct (`gfxPlatformFontList.cpp InitializeFamily` reached from `FindFontForChar`
vs `AddFamilyToFontList`), so a single added field `path=0/1` at the child send would
make r1-vs-pathB attribution explicit instead of stack-inferred. Flag as an *optional
next-step patch delta*, not applied now.

Caveat: rich IPC markers (seqno/otherPid) reach the **profiler JSON**, not this WPR
ETL (§0, RICH_IPCMARKER_ETW_PAYLOAD NOT VERIFIED). So the next round should read
`MOZ_PROFILER_SHUTDOWN` JSON, and/or a patched build, not rely on stock ETW for T2/T4/T8.

---

## 6. Concrete font-family identification scheme (how to map requests → page CSS)

Goal: for each `Msg_InitializeFamily(generation, familyIndex, aLoadCmaps)`, name the
family and, where possible, tie it to a CSS declaration.

1. **familyIndex → family name:** already in v3 `init-begin idx= key= name=` (parent
   resolves the SharedFontList family at that index and emits key/display name).
   So with a built patch, index→name is direct; no new work needed.
2. **family name → CSS `font-family`:** the pinned `docs.css` uses two real stacks:
   - body (docs.css:72): `-apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter",
     "Segoe UI", system-ui, sans-serif` — on Windows the first *installed* ones are
     **Segoe UI**, then generic.
   - mono (docs.css:76): `ui-monospace, "SF Mono", "JetBrains Mono", Menlo, **Consolas**,
     monospace` — on Windows first installed is **Consolas** (+ Consolas Italic/Bold).
   - The pilot5 faulted families (Consolas I/Z, Segoe UI Light/Semilight/…, Calibri,
     SegoeUI Symbol) are precisely these first-present members + DirectWrite system
     defaults → consistent with **normal** text-run construction, not a pathological
     or corrupt-font path.
3. **transaction → CSS element:** needs the *content* JS/style stack (which style
   rule resolved to this family at `AddFamilyToFontList`) plus a page CSS rule index.
   v3 gives family name; tying to a specific selector requires either (a) the content
   stack walk already in the profiler, or (b) a small addition stamping the
   `nsAtom`/property at `AddFamilyToFontList`. Recommend (b) only if the cold run shows
   a single dominant family worth attributing.
4. **fallback glyph → char/script:** for the r1 `FindFontForChar→SearchAllFontsForChar`
   path, v3's `aLoadCmaps=true` + the caller path + the content reflow stack
   (which `nsTextFrame`) is the lever; a per-char `ucsd` on the send marker would be a
   *further* optional delta (flag, do not add now).

---

## 7. Magpie-side classification (pinned e752778c / Dec snapshot — NOT live)

Using the pinned snapshot only (`live-contributors-2026-12-13.html` sha `c34aadb5…`;
original-era `contributors-page.html` sha `9fedf5d9…`, 87 cw-part / 3,477 `<tr>`;
`docs.css`, `wall.js` under `artifacts/firefox-wall-diagnostic/`). I did **not** use
the live site and **not** claim anything about current Magpie.

| hypothesis | evidence | verdict |
|---|---|---|
| **C. corrupt / abnormal font files** | none; the .ttf that faulted are stock Windows system fonts (Calibri/Consolas/Segoe), mapped+read normally | **NOT SUPPORTED** — do not assert |
| **B. pathological CSS font order forcing extra init** | docs.css stacks are conventional (system-ui style + standard mono list); the initialized families are the *expected first-present* ones | **NOT SUPPORTED** by current evidence (would need transaction→CSS mapping, §6) |
| **A. normal fonts, Firefox cold init genuinely expensive** | **supported on the GHA path**: session-09 (clock-corrected) measures the explicit-CSS-family sync dispatch 96.2% inside parent `LoadCmapsRunnable::Run()` across 9 captures (max 197.4 ms). BUT the *leaf* cause (disk vs page-fault vs internal DWrite wait) and the r1 fallback-path-under-cold case are still unproven (warm runs ≤19 ms) | **SUPPORTED for the GHA explicit-CSS path; OPEN for cold magnitude + r1 fallback path** |
| **D. Firefox sync IPC + thread scheduling** | the mechanism session-09 identifies is exactly this: the sync `MessageTask` is queued behind a run-to-completion `LoadCmapsRunnable::Run()` (idle-priority, one family/Run, no yield) on GeckoMain — a scheduling/serialization effect, not IPC priority starvation. r1 separately = parent BiDi/SQLite busy (Comment #5) | **SUPPORTED as the mechanism** (dispatch-queue head-of-line), font-leaf cause still open |
| **E. harness (BiDi) caused/amplified the 922.91 ms** | 2 polls inside window; no-BiDi ≤11 ms | **STRONGLY SUSPECTED, NOT PROVEN** (specific to r1) |

**Classification I can defend:** the long-IPC mechanism is **(A)+(D)** — a real
`LoadCmapsRunnable` (font) head-of-line blocks the sync IPC dispatch — for the GHA
explicit-CSS path, with the *leaf* (why `Run()` is slow: disk/pagfault/DWrite) and the
r1-fallback-under-cold case still **open**. **E** is the r1 story. **B and C are NOT
supported** — do not blame Magpie's CSS or fonts on this evidence. The page's *own* JS
calls `getComputedStyle`/`getBoundingClientRect`/`IntersectionObserver` (page behavior,
not harness), a confound held constant since all cases use the same pinned snapshot.

---

## 8. Final judgment + next-step recommendation

**Best current explanation, split by path (do not merge):**
- **r1's 922.91 ms** (glyph-fallback `FindFontForChar` path, live site): parent was busy
  with first-navigation Places/SQLite + BiDi `script.evaluate`, **zero font frames**
  sampled → most consistent with **harness + parent-busyness (E/D)**, not font I/O. The
  no-BiDi warm re-runs (B1/B2/B3, ≤11 ms) are compatible but *not* cold-matched, so this
  stays **strongly suspected, not proven**.
- **GHA cold's 294 ms** (explicit-CSS-family `AddFamilyToFontList` path, clean CI VM,
  no BiDi): this is the strongest real-font evidence — session-09 (clock-corrected) puts
  the sync dispatch delay **96.2% inside `LoadCmapsRunnable::Run()`** (DirectWrite cmap
  work on another family, blocking the run-to-completion loop from dispatching the queued
  sync task; TX3/TX4 dispatch-dominated with handler ~0, TX6 handler-dominated at
  24.7 ms). So a **real font head-of-line cost exists on this path**,
  but (i) its *leaf* — disk read vs page fault vs internal DirectWrite wait — is unresolved,
  (ii) family identity is unmeasured, and (iii) it is the explicit-CSS path, not r1's.
- **pilot5 (warm, ≤19 ms)** proves font files map+fault in-window (layers 1–3) but not
  causality (layer 4).

**Ruled out / withdrawn:** content-visibility:auto failure (Comment #2); "922.91 ms = 923
requests" (1 transaction); repro.html as a font-IPC reproducer; "Magpie fonts corrupt or
CSS pathological" (no evidence).

**Still the open crux:** (a) whether a **cold-OS-font-cache + no-BiDi** run of the **r1
fallback path** reproduces a long stall; (b) whether `LoadCmapsRunnable::Run()`'s cost is
**disk / page-fault / internal DWrite** (the A-vs-D leaf); (c) which **family** each request
is and whether it maps to a CSS declaration.

**Recommendation on v3 / build — now more favorable, but still gated:**
Because GHA cold already shows a font head-of-line, v3 is the correct instrument to (1) pin
the **leaf** (does `Run()` block on file reads vs faults vs DWrite — pair the patched
profiler with a **CSwitch-bearing** WPR or the profiler's own wait reasons), and (2) resolve
**family identity** (`init-begin idx=/key=/name=`) and the **r1-vs-pathB** caller split
(optional `path=` field, §5). So:
- **First** run the **stock §4 cold×BiDi matrix on the r1 fallback path** (no build needed) —
  it decides whether the *headline* 922.91 ms is font or harness, and whether cold cache even
  matters, without spending CI.
- **Then** push v3 + dispatch `fontinit-diagnostic-build.yml` **iff** the stock matrix (or the
  existing GHA evidence) confirms a cold font stall worth attributing — v3 then resolves the
  leaf + family + path that profiler alone cannot.
- v3 **must** be used instead of the currently-pushed v2 for any build: **remote v2 has a
  deterministic compile error** (`MarkerTaskEvent` `aStartIndex`), so the branch of record
  cannot build today; v3 fixes it.
- Gated actions (each needs user approval per §7, none done this session): (1) push v3 →
  `diagnostic/fontinit-loadcmaps`; (2) dispatch the build; (3) run the §4 matrix on a
  cold-cache runner/VM. I will not execute any without a go-ahead, and I do not treat
  SOURCE_AUDIT PASS as compile-pass.

**Deliverables produced this session (all new/amended, no original touched):**
- `reports/reconciliation-gates.json` (v2 schema; 9 required gates + provenance + layers).
- this file.
- amendments to `reports/LOADCMAPS-STOCK-RELEASE-ETW-CAPTURE-REPORT.md` and
  `reports/LOADCMAPS-ETW-AND-PATCH-RECONCILIATION-REPORT.md` (correction banners; the
  "font I/O caused the wait" over-claim downgraded to co-timing; numeric table).
- `evidence/bug2104915-comments.json` (all 6 comments verbatim; Comment #5 authoritative).

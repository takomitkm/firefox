# Independent Investigation A — Font IPC Hypothesis Validation
## Bug 2104915 — Final Verdict

**Investigator**: Independent sub-agent (Investigation A)
**Date**: 2026-12-14
**Primary target**: Bug 2104915 — https://bugzilla.mozilla.org/show_bug.cgi?id=2104915
**Sources pinned**: mozilla-central `37cde210054934bf909a7b6bb83a4c3e51441d0f`; Firefox 162 release `8468e200827df6a0b6a7a92de4a75171106321ca` (unresolvable on hg — see §8).
**Firefox build**: 162.0, xul.pdb Breakpad ID `1E17D5D760F3980C4C4C44205044422E1`

---

## 1. Final verdict

### **B — PARTIALLY CONFIRMED** (leaning strongly toward **C — SEPARATE ISSUE**)

The synchronous font-family initialization IPC mechanism is **real, source-confirmed, and
profile-confirmed** — but it explains **a subset** of the performance problem, and it does
**not** explain the original standalone `repro.html` test case at all.

Two independent lines of evidence:

1. **The original Bug 2104915 reproduction (repro.html) does NOT trigger the font IPC stall.**
   On the same cold GHA Windows runner, the self-contained JS-free `repro.html` issued
   **1 `InitializeFamily` IPC call (2.0ms / 4.3ms / 0.3ms)** per cold run, total stall
   contribution ≈ 0. Its largest DoFlush was 118.7ms and was **CPU-bound** (9.86ms CPU in 116
   samples ≈ full core), i.e. real layout work, **not** an IPC wait. The original bug's
   reported behavior is not caused by this mechanism.

2. **The font IPC stall IS a real cold-start phenomenon on the live page** (the
   `usemagpie.ai/docs/contributors` snapshot). The original r1 live profile's 929ms
   "uninterrupted layout" is **one single synchronous `Msg_InitializeFamily` IPC call**
   (5914.05→6837.0 = 922.9ms), not 923 requests. On the cold GHA runner the live page
   issued **6 `InitializeFamily` calls (294ms total, max 197.4ms)** in run1; warm repeats
   dropped to 6 calls / 4.6ms and 5 calls / 4.3ms.

**Corrected finding vs the prior root-cause report**: the prior report's framing
"923/930 samples in the font IPC path → 292 font-family initialization IPC calls" conflates
**sampling frequency with operation count**. 923 samples = 1 IPC call; 292 samples = 6 IPC calls.
The mechanism exists and is real; the magnitude in *calls* is far smaller than the
sample-count language implied.

---

## 2. What is confirmed (exact reproductions and commands)

### 2.1 The 929ms stall = one synchronous IPC call (r1 live profile)

Raw evidence: `artifacts/firefox-wall-diagnostic/profile-runr1.json` (336MB, untouched).
Window extracted with independent decoder (`scripts/verify_window.py`,
`scripts/dump_stack.py`, `scripts/classify_window.py`), profile is multi-process (10
processes; content-process main thread = proc4, pid 28768).

| Measurement | Value |
|---|---|
| `DoFlushPendingNotifications` marker span | 5910.57 → 6840.06 = **929.49ms** |
| `PContent::Msg_InitializeFamily` IPC marker span | 5914.05 → 6837.0 = **922.9ms** |
| Samples in window with `InitializeFamily` as deepest resolved frame | **923 / 930** |
| Content main-thread CPU during window | **6.6ms** (6614798 µs; 9 of 930 samples nonzero) |
| Actual IPC **messages** (marker start/end pairs) | **1** (not 923) |
| Other content processes (proc1,2,3,5,6,7,8) during window | idle-waiting, 0 IPC; proc2/proc3 CPU is idle-loop |
| `RebuildFontList` / `font-info-updated` / `UpdateFontList` markers | **0 anywhere** in profile |

**Call chain (leaf-first, independently decoded from raw profile + symbol map):**

```
ntdll wait (0x7ffcd18da064)
→ mozilla::ipc::IProtocol::ChannelSend
→ gfxPlatformFontList::InitializeFamily(fontlist::Family*, bool)   [gfxPlatformFontList.cpp:1962]
→ PContent::Msg_InitializeFamily                                   [PContent.ipdl:1544]
→ gfxFontGroup::FindFontForChar                                    [gfxTextRun.cpp:3250]
→ gfxFontGroup::ComputeRanges<char16_t>
→ gfxFontGroup::InitScriptRun<char16_t>                            [gfxTextRun.cpp:2928]
→ gfxFontGroup::MakeTextRun<char16_t>                              [gfxTextRun.cpp:2563]
→ BuildTextRunsScanner::BuildTextRunForFrames
→ nsTextFrame::ReflowText → nsLineLayout::ReflowFrame
→ nsBlockFrame::Reflow → nsTableCellFrame::Reflow → nsBCTableCellFrame::Reflow
→ nsTableRowFrame::Reflow → nsTableRowGroupFrame::Reflow → nsTableFrame::Reflow
→ nsTableWrapperFrame::Reflow → ... → PresShell::DoFlushPendingNotifications
```

So the r1 window's stall is via **`gfxFontGroup::FindFontForChar` → `SearchAllFontsForChar`
→ `InitializeFamily(this, true)`** (cmap-loading variant).

### 2.2 Cold-live IPC calls (GHA runner, run 49125630223)

Workflow: `.tmp/bug2104915-gha/.github/workflows/font-cold.yml`; script `scripts/run_cold.py`.
Fresh `windows-latest` VM per run = genuinely cold OS font cache + cold Firefox process.
Profiles at `gha-results/49125630223/`. Actual IPC call counts (marker start/end pairs,
measured independently):

| Profile | `InitializeFamily` **samples** | **Actual IPC calls** | Total span | Max single call |
|---|---:|---:|---:|---:|
| live r1 (cold) | 292 | **6** | 294.0ms | 197.4ms |
| live r2 | 5 | **6** | 4.6ms | 1.4ms |
| live r3 | 4 | **5** | 4.3ms | 1.6ms |
| repro r1 | 2 | **1** | 2.0ms | 2.0ms |
| repro r2 | 4 | **1** | 4.3ms | 4.3ms |
| repro r3 | 0 | **1** | 0.3ms | 0.3ms |

Cold-live per-call durations: `[(154.8,6.7),(429.9,0.4),(470.1,197.4),(718.5,64.2),(782.7,0.2),(782.9,25.2)]`.

The live cold r1's `InitializeFamily` trigger chain (from `live-init-chains.json`,
leaf-first) is **`gfxFontGroup::AddFamilyToFontList`** → `InitializeFamily(aFamily)` (no
cmaps, `gfxTextRun.cpp:2120`) → `SendInitializeFamily` → parent `GetFacesInitDataForFamily`
+ `AddFaces`. This is the **family-formation** path (find faces by style), distinct from the
r1 929ms window's **cmap-loading** path.

### 2.3 The original repro.html does not reproduce it

`repro.html` (1066202 bytes, identical sha across `bugzilla-drafts/`, `evidence-snapshot/`,
and GHA fixture) is JS-free, self-contained, 88 `<div class="cw-part">` each wrapping
`<table class="cw">`, ~3,520 `<tr>`, ~700 `<details>`, CSS `content-visibility:auto;
contain-intrinsic-size:auto 7360px`.

Cold GHA repro runs:
- **1 `InitializeFamily` IPC call** per run (2.0 / 4.3 / 0.3 ms) — total stall ≈ 0.
- Largest DoFlush = 118.7ms (run1), CPU-bound (9.86ms CPU / 116 samples ≈ 85 µs/sample =
  full core) — a genuine reflow, **not** an IPC wait.
- `FindFontForChar` samples: 0 / 0 / 0 (no font-match IPC during text shaping).

Conclusion: the standalone test case does **not** trigger the synchronous font IPC stall.
The stall is a live-page phenomenon tied to the page's font environment (external CSS/JS,
many distinct font families / glyphs / scripts), not the self-contained repro's single
`system-ui` family.

---

## 3. Source-level call path (independently verified at pinned revision)

Files fetched/verified at `37cde210` (corpus byte-identical to archived copies, sha256
`3c719c86...`):

- `gfx/thebes/gfxPlatformFontList.cpp`
  - `InitializeFamily(Family*, bool)` :1962–2018. Child branch :1979
    `SendInitializeFamily(GetGeneration(), index, aLoadCmaps)` — **synchronous**, no
    `returns()` clause. Parent branch :1986–2015: `GetFacesInitDataForFamily` +
    `aFamily->AddFaces(list, faceList)`; if `aLoadCmaps`, `CreateFontEntry`+`ReadCMAP()`
    per face + `SetupFamilyCharMap`.
  - Parent entry `InitializeFamily(uint32,uint32,bool)` :3207–3228, generation-guarded.
  - `FindSharedFamily` :1923 calls `InitializeFamily(family)` (no cmaps) when
    `!family->IsInitialized()`.
  - `StartCmapLoading`/`LoadCmapsRunnable` :1581–1684 (Idle priority, one family per
    idle callback, generation-guarded, idempotent, ends `NotifyUpdatedFonts(false)`).
  - `InitFontList()` :850 calls `InitializeFamily(fam.mShared)` for default font (parent-side).
- `gfx/thebes/gfxTextRun.cpp` (implementation of `gfxFontGroup`, declared `gfxTextRun.h:937`)
  - `gfxFontGroup::MakeTextRun` :2563; `InitScriptRun` :2928; `FindFontForChar` :3250;
    `FindFallbackFaceForChar` :3162–3205; `AddFamilyToFontList` :2117–2130.
  - **`AddFamilyToFontList`** :2120: `if (!aFamily->IsInitialized() &&
    !pfl->InitializeFamily(aFamily)) return;` — the live-page cold trigger (no cmaps).
  - **`FindFallbackFaceForChar(fontlist::Family*)`** :3174–3195: async bypass at :3182–3186
    (`gfx_font_rendering_fallback_async` && !parent → `StartCmapLoadingFromFamily`+return),
    else `SearchAllFontsForChar(list,&data)` at :3190.
- `gfx/thebes/SharedFontList.cpp`
  - `Family::SearchAllFontsForChar` :507–588: if `mCharacterMap` null, calls
    `InitializeFamily(this, true)` :521 (this is the **cmap-loading** path — the r1
    929ms window's trigger), then per-face `WSSDistance`/`HasCharacter`.
  - `Family::AddFaces` :208–279: `MOZ_ASSERT(XRE_IsParentProcess())`, `mFaceCount>0`
    guard (idempotent), shmem `Alloc` + `new(face) Face(aList,*initData)` +
    `SetCharacterMap`.
- `dom/ipc/PContent.ipdl`
  - :1449–1508: startup shares shmem blocks with **family name records only**; faces,
    style metadata, cmaps NOT shared ("loading all font data at startup is too expensive").
  - :1538–1545: `sync InitializeFamily(uint32 aGeneration, uint32 aFamilyIndex, bool aLoadCmaps)`
    — comment: "This is a sync message because the content process cannot complete its
    font-matching until the family is fully populated with Face records. If we make it
    async, content processes will reflow using fallbacks, and then have to reflow again
    once all the font information needed becomes available."
  - :1564–1565: `async SetCharacterMap` — child publishes cmaps to avoid duplicate work.
  - :1613: `async StartCmapLoading`; :769 `[Priority=mediumhigh] async RebuildFontList`.
- `dom/ipc/ContentParent.cpp` :5732–5739 `RecvInitializeFamily` → platform font list.
- `dom/ipc/ContentChild.cpp` — child receives shmem blocks at launch.

**Why sync?** The IPDL comment is explicit: content cannot complete font-matching until the
family's Face records are populated in shmem; async would force a second reflow. The "return
value" is shmem data, not an IPC payload.

**What data is transferred?** Parent writes Face records (name, style weight/width/slant,
charMap pointer) into shared memory via `Family::AddFaces`. With `aLoadCmaps=true`, parent
also reads each face's cmap (DirectWrite `TryGetFontTable('cmap')` → `gfxFontUtils::ReadCMAP`)
and stores it in shmem via `SetCharacterMap`/`SetupFamilyCharMap` so the child can match
without its own font-file access ("content-process file access overhead, which is crippling
for DirectWrite on Windows" — :1991–1994).

**What's already in SharedFontList?** Family names + a generation counter. Faces, style
metadata, cmaps are lazy. `Family::IsInitialized() == !mFaces.IsNull()`;
`IsFullyInitialized() == IsInitialized() && !mCharacterMap.IsNull()`.

**Is IPC sync because of font-fallback correctness?** Yes — the IPDL comment; making it
async changes when faces/cmaps are available, which changes which font matches, which would
need a second reflow and could change fallback ordering.

**Are requests deduplicated?** Partially: `AddFaces` guards `mFaceCount>0` (idempotent);
`InitializeFamilyRunnable` (:1949–1952) re-checks; `SearchAllFontsForChar` re-checks
`mCharacterMap` after the call. But within a single process the content main thread issues
`SendInitializeFamily` synchronously one at a time — each is a full round trip; no batching.

**Can initialization already happen on a background thread?** Parent: `gfxPlatformFontList::Initialize`
:294–313 creates a startup thread only when `gfx.font-list-omt.enabled && !InSafeMode()`.
On Windows that pref defaults **false** (`StaticPrefList.yaml:8151–8157`) → **no** background
init thread in release builds. `gfx_font_rendering_fallback_async` defaults **true**
(:8228–8231), but the async bypass only exists in `FindFallbackFaceForChar` and
`GlobalFontFallback`; the **family-formation path** (`AddFamilyToFontList`) and the
**per-family cmap path** inside `SearchAllFontsForChar` are **still synchronous**.

---

## 4. Cold vs warm font-cache validation

- **Cold OS font cache**: GHA `windows-latest` runners are freshly provisioned VMs; each job
  installs Firefox 162 into `RUNNER_TEMP` and runs with a brand-new profile. The OS font cache
  (`%LOCALAPPDATA%\Microsoft\Windows\Fonts\` etc.) is genuinely cold — first run touches every
  font file. The run records show `wall=3.58/2.97/3.22s` (live) and `2.03/1.47/1.50s` (repro).
- **Cold Firefox process**: `--new-instance --no-remote --profile <fresh>` each run.
- **Warm**: runs 2/3 in the same job reuse the now-warm OS font cache (same VM). Live warm
  runs drop from 294ms → 4.6ms → 4.3ms total IPC span; repro stays ≈0. This is the cold/warm
  signature of the mechanism.
- **Limitations / documented cache state**:
  - The workflow runs 3 sequential captures in **one** job → run1 = cold, runs 2/3 = warm.
    It does **not** reboot between runs, so there is no separate "cold process + warm OS
    cache" cell — only cold+cold then warm+warm. A 2×2 matrix (cold process × cold/warm OS
    cache) was **not** run; I flag this as a gap.
  - No system font was deleted or modified; no user font installed; no VM snapshot restore —
    consistent with the constraint not to disrupt the user's font services.
  - The r1 live profile was captured on the **user's machine** (warm OS cache, warm process)
    yet still produced a 929ms stall — so the mechanism is not purely "cold OS cache"; a
    **cold shared-font-list state in the content process** (family names only, faces/cmaps
    not yet populated) is sufficient when a family is first needed during layout. The GHA
    cold runs reproduce the same shape at smaller scale (197ms single call).
- **Repeatability**: 3 runs per case; the cold→warm drop is consistent (live 294→4.6→4.3ms;
  the single-call-per-run is consistent for repro). Machine-load bias is mitigated by the
  runner VM and by measuring IPC *span* (not wall time).

---

## 5. Alternative explanations — actively excluded

Scanned the r1 profile for every alternative listed in the assignment:

| Alternative | Evidence | Verdict |
|---|---|---|
| Font-list rebuild (`RebuildFontList`) | **0** `RebuildFontList`/`UpdateFontList`/`font-info-updated`/`FontInfoChanged` markers anywhere in r1 (all 10 processes) | Excluded — no rebuild precedes or coincides with the stall |
| `font-info-updated` observer | 0 markers; `NotifyObservers` markers in proc4 are unrelated (DOM events) | Excluded |
| DirectWrite initialization | `NtCreateFile` markers at 5905–5914 & 6837 = font-file access, but these bracket the IPC, not cause it; no DWrite init in the stall stacks | Excluded (font-file access is the *result* of parent cmap loading, not a separate cause) |
| Parent-process serialization/contention | Other content processes are idle (0 CPU in window); parent has no markers 5400–7000 and its sampler stopped at 1940ms — **not observable** (see §8) | Not fully excluded but no evidence of parent contention |
| Font-family fallback search / cmap init | These are the *content* of the IPC (see §3), not separate causes | Same mechanism |
| Style flushes | Styles markers at 5910 (0.067ms) and 6840 (0.001ms) — trivial | Excluded |
| Reflow scheduling / geometry | Reflow frames present in the stack *above* the IPC, but they are the caller, not a concurrent cause | Excluded — the 929ms is the IPC wait inside the reflow |
| Frame construction / parser | No ContentRangeInserted in the 929ms window; parse completed earlier | Excluded for this window |

The `font-info-updated` event that "precedes" the stall in the earlier narrative is **not
present** — no such marker exists in r1. There is no causal link; the stall is the
synchronous `InitializeFamily` IPC from within text layout.

---

## 6. Technical assessment of C1-A through C1-D

Verdict on the **direction** of C1: the goal (reduce the synchronous IPC wait) is aimed at a
real mechanism, but **C1 as a whole is not the right fix for Bug 2104915's original repro**,
because that repro does not hit this mechanism at all. C1 would only help the **separate
live-page cold-start issue**.

### C1-A: Batch initialization
- **Source changes**: `PContent.ipdl` new `sync InitializeFamilies(generation, indices[],
  loadCmaps)`; `ContentParent.cpp` handler looping; `gfxPlatformFontList.cpp` :1979 call site
  and `gfxTextRun.cpp:2120` (`AddFamilyToFontList`), `:3190`/`:521` (`SearchAllFontsForChar`).
- **Does IPC count decrease?** Yes (N→1 when several families needed in one layout), but the
  r1 window is already **1** call for 922.9ms — batching cannot help the *stall duration*,
  only reduce the *number* of round trips. Cold-live r1's 6 calls could become 1–2, but the
  dominant cost (the 197.4ms single call in run1; 922.9ms in r1) is **parent-side work**, not
  round-trip latency.
- **Does total work decrease?** No — same face enumeration, same cmap reads.
- **Does main-thread stall decrease?** Marginally (fewer round trips), but the parent-side
  work dominates; **not the fix** for the 929ms.
- **Fallback correctness**: preserved if per-family failure semantics kept (a missing family
  must still report uninitialized so fallback continues).
- **Memory/startup**: no new persistent structures.
- **Thread-safety**: still sync on content main thread; parent handler on parent main thread;
  generation guard once.
- **Dynamic fonts**: covered (parent enumerates live list).
- **Risk**: IPDL surface + must preserve idempotence.

### C1-B: Pre-initialization (browser process)
- **Source changes**: `gfxPlatformFontList.cpp` `Initialize()` :294–313 / `InitFontList()`
  :832–857; enable `gfx.font-list-omt.enabled` on Windows (pref-only variant, but that only
  inits the shared list *structure*, not faces/cmaps).
- **IPC count**: decreases only if prepopulation covers the families later needed; the live
  page needs a specific set (contributors table fonts) that is not known at startup.
- **Total work**: unchanged (same face/cmap reads, just earlier); startup cost rises.
- **Main-thread stall**: the *stall* is eliminated only if prepopulation finishes before
  first text layout — but the whole point of the sync IPC is that the family set is unknown
  until layout; pre-populating all faces/cmaps is explicitly rejected (`PContent.ipdl:1461–1466`,
  "too expensive").
- **Fallback correctness**: changing *which* families are pre-initialized changes when
  fallback data is available → must be measured.
- **Memory**: prepopulating all families at startup is the rejected trade-off.
- **Risk**: generation guards + cmap publication safety (bug 2058618).

### C1-C: Shared metadata reuse
- **Source changes**: none beyond what exists — `IsInitialized()`/`IsFullyInitialized()`
  checks already gate the IPC (`AddFaces` guard `SharedFontList.cpp:210–213`;
  `InitializeFamily` re-check `:1984`; runnable re-check `:1949–1952`).
- **IPC count**: already minimized for the common case; the remaining win is only if the
  initial shmem is enriched with more face metadata (→ C1-B).
- **Total work**: unchanged.
- **Main-thread stall**: not changed (the first use of an uninitialized family still stalls).
- **Risk**: reading shmem without generation guard can use stale data after rebuild
  (`:3215–3217`, `:3281–3283`) — must preserve guards.

### C1-D: Background initialization (existing machinery, earlier)
- **Source changes**: `gfxPlatformFontList.cpp:1581–1684` (`LoadCmapsRunnable`,
  `StartCmapLoading`) trigger at `InitFontList()` post-setup :832–857 and/or raise priority
  from Idle.
- **Does it remove the main-thread wait?** It **converts** the sync call into a no-op *if*
  the family was pre-populated — but the sync path still exists for families not yet covered,
  and the async path relies on a **second reflow** (bug 1936489: the runnable deliberately
  stays Idle because deadline-based scheduling regressed perf). For the r1 929ms case, the
  family being initialized is encountered mid-reflow; background preloading cannot know
  which family the reflow needs before the reflow asks.
- **Does IPC count decrease?** Yes for pre-covered families (no IPC needed), but the
  `NotifyUpdatedFonts(false)` reflow it triggers adds work.
- **Main-thread stall**: reduced only for families preloaded early; the first-encountered
  family during the critical reflow still stalls synchronously.
- **Fallback correctness**: records-only, generation-guarded, idempotent → preserved.
- **Thread-safety**: respects RWLock/strong-ref via existing `AddFaces`/`SetupFamilyCharMap`.
- **Risk**: bug 1936489 (Idle priority is deliberate); raising priority can regress perf.

### Synthesis
**No C1 variant fixes the original Bug 2104915 reproduction** because that reproduction does
not hit the font IPC mechanism. For the **separate live-page issue**, C1-A/D address the
mechanism but the dominant cost (parent-side face enumeration + cmap reads, up to 922.9ms for
one family's cmaps on the user's warm machine) is **not** a round-trip-latency problem that
batching solves. C1-D (earlier bounded preloading) is the most defensible generic direction
but requires a patched build + cold/warm matrix + font-selection comparison to validate, and
must not regress bug 1936489. C1-B is a pref-only experiment worth measuring first (zero code).

---

## 7. Remaining uncertainties

1. **Parent-side work during the 922.9ms is not directly observed.** The parent (proc0, pid
   3920) sampler stops at 1940ms; the profile was captured with a shared buffer and the
   parent's main thread was not sampled during the stall. We cannot see whether the 922.9ms
   is parent CPU (DirectWrite cmap read of a large font family) or parent-side blocking on
   another resource. This is the single largest gap. The 923-sample / 6.6ms-CPU asymmetry
   only proves the **content** main thread is blocked; the parent-side cost is inferred from
   `NtCreateFile` markers and source, not measured.
2. **Release revision `8468e200` is unresolvable** on `hg.mozilla.org/releases/mozilla-release`
   (404, "unknown revision"). The 162 release sources archived in `source/release/` only cover
   the layout frames (nsBlockFrame, nsFlexContainerFrame, nsTableFrame, nsTableWrapperFrame,
   nsIFrame); the font/IPC files were not archived for release. I verified behavior at
   **central `37cde210`** and cross-checked the release layout files; the font/IPC behavior
   may differ slightly in 162 release (e.g. `gfx.font-list-omt.enabled` default).
3. **`gfx_font_rendering_fallback_async` defaults true** at central, yet the r1 profile shows
   a synchronous IPC via `FindFontForChar`. The async bypass exists only in
   `FindFallbackFaceForChar`/`GlobalFontFallback` — not in `AddFamilyToFontList` or
   `SearchAllFontsForChar`'s per-family cmap load. This is consistent with what the profile
   shows (sync via `FindFontForChar`), but it means the async pref does **not** cover the
   paths that actually stall — worth stating explicitly to avoid a "just flip the pref"
   recommendation.
4. **Sampling is 1ms-interval** (`MOZ_PROFILER_STARTUP_INTERVAL=1`); the 923 samples are a
   time-proportional proxy, not a count. IPC message counts are authoritative (from markers).
5. **No cold × warm 2×2 matrix** (see §4). The GHA design conflates cold-process with cold-OS-cache
   for run1.
6. **No patched Gecko build** was available; C1 validation would require building
   `mozilla-central` with a patch and re-running the cold/warm matrix + font-selection
   comparison — not done in this investigation (and outside the no-implementation scope).

---

## 8. Recommended next experiment

1. **Parent-side attribution**: capture a profile with the parent process sampled through the
   stall (e.g. `MOZ_PROFILER_STARTUP` + parent feature set, or a dedicated `ipcmessages` +
   `processcpu` capture on the live page with a cold profile) to determine whether the
   922.9ms is parent CPU or parent-side blocking. This is the decisive missing datum.
2. **2×2 cold/warm matrix** (cold process × cold/warm OS font cache) using a disposable VM
   snapshot, to separate OS-cache warmth from process-cache warmth.
3. **C1-D experiment**: build `mozilla-central` with a bounded `StartCmapLoading(0)` prewarm
   at `InitFontList()` post-setup (generation-guarded, Idle priority unchanged) and measure
   the cold-live matrix; verify font selection unchanged via a font-selection comparison.
4. **Confirm the release-162 font/IPC source** (fetch the actual 162 release tree via a
   resolvable channel — the hg rev is not resolvable, so use the 162.0 source tarball or the
   ESR/tag) to close uncertainty #2.

---

## 9. Deliverables (preserved, not modified)

- Raw r1 live profile: `artifacts/firefox-wall-diagnostic/profile-runr1.json` (336MB, untouched).
- Symbol maps: `artifacts/firefox-wall-diagnostic/bug-2104915/symbols/*.json`, `xul.pdb`.
- GHA cold/warm profiles + symbolized results: `gha-results/49125630223/`.
- Source corpus at `37cde210`: `C:/Users/takomi/AppData/Local/Temp/bug2104915-src/` +
  `artifacts/firefox-wall-diagnostic/bug-2104915/source/central/` (byte-identical, sha256 verified).
- This investigation's independent scripts: `.tmp/fontipc-investigation-a/scripts/`.
- This report: `.tmp/fontipc-investigation-a/FINAL-VERDICT.md`.

---

## 10. Verdict summary (re-stated)

**Primary conclusion: B — PARTIALLY CONFIRMED, with the critical caveat that the original
standalone reproduction (the actual Bug 2104915 target) does not trigger the mechanism at all
(points to outcome C — SEPARATE ISSUE for the original bug).**

- The font IPC stall is **real and source-confirmed** (sync `InitializeFamily` → parent face/
  cmap population in shmem), and **profile-confirmed** on the live page (r1: 1 IPC call =
  922.9ms of a 929.5ms DoFlush; cold GHA live r1: 6 calls = 294ms; warm: 4.6/4.3ms).
- It is **not** the cause of the original `repro.html` test case (1 call / ≤4.3ms; largest
  DoFlush is CPU-bound layout).
- The prior report's "923 samples → 292 IPC calls" language **overstates the operation count**
  by conflating sample frequency with message count. The mechanism exists; the *call count* is
  far smaller. C1's premise (many round trips that batching can collapse) is not supported by
  the evidence for the dominant stall — the dominant cost is a **single** 922.9ms synchronous
  call, whose cost is parent-side work, not round-trip latency.

**A well-supported outcome.** This investigation **falsified the strongest version of the
hypothesis** (that the original repro triggers many font IPC calls) and **confirmed the
weaker version** (that a single sync font IPC explains the live-page 929ms stall). C1 is
therefore **not the right direction for the original Bug 2104915**, and only a partial (and
unproven) direction for the separate live-page cold-start issue.

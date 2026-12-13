# Phase 4–6 — Decision and deliverables (font IPC stall, Bug 2104915)

## Phase 4 — Evidence-backed PoC decision: NO PATCH

After Phase 1 (GHA cold/warm) and Phase 2 (exact-source analysis), I do **not** submit a code patch.
Reasoning:

1. **The stall is real but conditional.** GHA cold run of the live snapshot produced **292
   `InitializeFamily` samples**; warm runs 5 and 4. r1's 929ms window had 923/930 samples in the
   same path. The stall requires a cold OS font cache / shared-font-list rebuild race.
2. **The original standalone testcase does NOT reproduce it.** The exact `repro.html` (zero JS,
   single font family, inline CSS) produced **2 / 4 / 0** `InitializeFamily` samples on the same
   cold GHA runner. Per the user's Phase 6 criteria this points to **outcome 3 — SEPARATE ISSUE**:
   the font IPC explains the live-site 929ms stall, not the original self-contained testcase.
3. **A safe minimal fix is not established.** The sync IPC is intentional (`PContent.ipdl:1538-1545`
   — async would force a second reflow). The data is Face/cmap records written into shmem
   (`gfxPlatformFontList.cpp:1962-2018`), so any batch must preserve generation guards, idempotence,
   and cmap RWLock/strong-ref semantics (bugs 2058618/2065346). The existing batch point
   (`LoadCmapsRunnable`) is deliberately Idle-priority (bug 1936489), and changing that can regress
   perf. Enabling `gfx.font-list-omt.enabled` on Windows would only init the shared list, not faces.
4. **No local Gecko build** (VS2022 without C++ workload; no full checkout). GHA can run the browser
   benchmark but building a patched Gecko on GHA would need a multi-GB checkout + hours of compile
   — disproportionate for an unproven cold-race fix.

Therefore: **architecture proposal only**, per the task's explicit "if no safe minimal implementation,
produce an architecture proposal rather than forcing a patch."

Recommended minimal candidate (not implemented, needs gfx review + patched build):
- Extend the existing parent-side `StartCmapLoading` / `LoadCmapsRunnable` path
  (`gfxPlatformFontList.cpp:1558-1684`) to pre-populate a **bounded prefix** of families at
  `InitFontList()` post-setup (`:832-857`) with generation guards and no synchronous startup wait.
  This turns later `InitializeFamily` calls into shmem hits without changing matching/fallback.
- Alternative (larger IPDL change): batch `InitializeFamily` for multiple family indices in one
  sync message (`PContent.ipdl:1544`, `ContentParent.cpp:5732`, `gfxPlatformFontList.cpp:1979`).
- Both must be validated with cold/warm matrices and font-selection comparisons on Windows
  DirectWrite before being proposed upstream.

## Phase 5 — Tests performed

**GHA cold/warm matrix** (`takomitkm/magpie` branch `ci/bug-2104915-cold-font`, run 49125630223,
workflow `.github/workflows/font-cold.yml`):
- `windows-latest` runner (fresh VM = cold OS font cache), Firefox 162 MSI, 1280×942 viewport,
  independent profile per run, headless screenshot + `MOZ_PROFILER_SHUTDOWN`, no geometry probes.
- 3 runs per case; raw profiles + `metrics-summary.json` uploaded as artifacts and preserved locally
  at `gha-results/49125630223/`. Artifacts were symbolized with the Mozilla symbolication API v5
  (`live-symbolized.json`, `repro-symbolized.json` in the same dir).

**Symbolized sample counts (cold run1 → warm run2/3)**:

| symbol (sample hits) | live run1 | live r2/r3 | repro r1 | repro r2/r3 |
|---|---:|---:|---:|---:|
| `InitializeFamily` | **292** | 5 / 4 | **2** | 4 / 0 |
| `FindFontForChar` | **367** | 4 / 4 | **0** | 0 / 0 |
| `MakeTextRun` | 458 | 24 / 26 | 187 | 15 / 8 |
| `BuildTextRunsScanner` | 458 | 24 / 26 | 187 | 15 / 8 |
| `nsTableWrapperFrame::Reflow` | 383 | 22 / 23 | 116 | 12 / 9 |
| `ProcessReflowCommands` | 475 | 40 / 40 | 194 | 25 / 15 |

This is decisive: on the same cold GHA runner the live page shows **292 profiler samples with InitializeFamily on the stack
and 367 samples with FindFontForChar** (sample hits, NOT call counts; exact IPC counts unknown), while the exact standalone `repro.html` issues **2 and 0**. Both drop to
single digits when warm. The stall is specific to the live page's font environment (external
CSS/JS, many glyphs/scripts), not the original self-contained testcase.

Local warm matrix (18 runs, 6 variants × 3) from the earlier investigation is in
`bench-results/matrix-213541.json`.

**Correctness**: no code changed → no font selection/glyph coverage changes to test. Baseline
correctness observations: 88 parts render, off-screen parts skipped (87/88), selected fonts
unchanged (no patch).

**Not run** (and why): OS restart / user font install (would modify user's system state; GHA fresh
VM provides a clean cold font cache instead); `@font-face src:local()`, variable fonts, worker
canvas — no patch to validate, and the GHA harness is for the repro benchmark, not a font test suite.

## Phase 6 — Final outcome

**Outcome 3 — SEPARATE ISSUE** (with a confirmed mechanism):

- The font IPC stall is confirmed on the live page under cold conditions (GHA run1 live init=292;
  r1 profile 923/930 samples, CPU 6.6ms/929ms).
- It does **not** occur in the original JS-disabled self-contained testcase (GHA 2/4/0 init samples),
  so it cannot be the cause of the standalone Bug 2104915 repro's behavior.
- The reported bug's cv skipping is correct (independently validated earlier: off-screen parts
  skipped; cv:auto reflow 6× less than cv:visible).

### Deliverables
- A: exact root-cause evidence — this doc + `PHASE2-FONT-IPC-SOURCE.md` + `FINAL-DELIVERABLE.md`
  (previous phase) + GHA artifacts.
- B: source references — `PHASE2-FONT-IPC-SOURCE.md` (all file:line at revision 37cde210).
- C: no patch — architecture proposal above + `PHASE3-OPTIONS.md` (A/B/C/D evaluation).
- D: regression tests — none (no code change); baseline test descriptions above.
- E: before/after benchmark — no patch; cold/warm baseline matrix provided (not a before/after).
- F: Bugzilla draft below (DO NOT POST).

## Bugzilla update draft (English, for user review — do not post)

```
Update on bug 2104915 (font-IPC line of investigation):

I profiled the reported page with native symbols and reproduced the cold/warm behavior on
GitHub Actions windows runners (fresh VM = cold OS font cache), Firefox 162, no geometry probes.

Findings:
1) The ~929ms "uninterrupted layout" from the original profile is a synchronous font-family
   initialization IPC stall, not layout computation: 923/930 samples in that window are
   gfxPlatformFontList::InitializeFamily -> PContent::Msg_InitializeFamily -> ChannelSend ->
   ZwWaitForAlertByThreadId, and the content main thread used only 6.6ms CPU over 929ms wall time.
2) On a cold GHA runner, the live-page snapshot's first run shows 292 InitializeFamily samples,
   367 FindFontForChar samples and 383 table-reflow samples; warm repeats drop to 4-23. The
   original standalone repro.html (zero JS, single font family) shows only 2 InitializeFamily
   and 0 FindFontForChar samples on the same cold runner. The font IPC does NOT reproduce in the
   self-contained testcase — this is a separate issue from the original Bug 2104915 repro.
3) The IPC is intentionally synchronous (PContent.ipdl): making it async would force a second
   reflow. The parent writes face/cmap records into SharedFontList shmem; there is an existing
   idle cmap loader (LoadCmapsRunnable), but it is deliberately Idle-priority (bug 1936489)
   and may not finish before first text layout.

Conclusion: the font IPC is a real cold-start issue for the live page, but it is separate from
the original standalone testcase's behavior. I am not proposing a table-wrapper change for this
bug (content-visibility skipping is correct here). A safe fix would need to extend the existing
generation-guarded, shmem-backed cmap preloading path (or batch InitializeFamily in IPDL) while
preserving font selection and cmap lifetime safety (bugs 2058618/2065346). This requires a
patched Firefox build and cold/warm validation before an upstream proposal.
```

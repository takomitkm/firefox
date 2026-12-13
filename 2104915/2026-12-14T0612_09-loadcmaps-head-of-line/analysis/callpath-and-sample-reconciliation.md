# Reconciliation: 292 content InitializeFamily samples vs per-transaction path claims

Bug 2104915, GHA run 49125630223, profile `profile-cold_live_1.json`.
Scope: read-only re-derivation from the raw profile; no original evidence modified.

## Bottom line

**The old claim is wrong, and the newer claim is right in its main split but wrong in one detail.**

* Old (`live-init-chains.json`): "292/292 follow `AddFamilyToFontList`, none contain
  `SearchAllFontsForChar`" — **false**. Only **7/292** samples use `AddFamilyToFontList`;
  **285/292** use `FindFontForChar` paths; **88/292** explicitly contain
  `SearchAllFontsForChar`.
* Newer: TX1/TX2 = `AddFamilyToFontList` / `aLoadCmaps=false`; TX3–TX6 =
  `FindFontForChar -> SearchAllFontsForChar` / `aLoadCmaps=true`.
  **Correct for TX1/TX2 and TX4/TX6; wrong for TX3.** TX3 (197 samples, the single
  largest bucket) is `FindFontForChar -> WhichPrefFontSupportsChar`, **not**
  `SearchAllFontsForChar`; the in-process `InitializeFamily(fam)` call there uses the
  pointer overload with the default `aLoadCmaps=false`.

The two reports describe the **same profile, same process, same 292 samples**. This is
not a different-dataset or different-path-at-different-time contradiction. It is a
**symbolization/filtering error in the old report** (single example stack generalized
to all 292) plus a **coarse over-generalization in the newer report** (all
`FindFontForChar` paths collapsed into the `SearchAllFontsForChar` / `aLoadCmaps=true`
case).

## Dataset identity (no dataset mismatch)

* `live-init-chains.json` says `"profile": "profile-cold_live_1.json"`; that is exactly
  the raw file re-read here.
* The 292 samples are all on **content process 6 / GeckoMain**, `pid=7960`, `tid=7928`,
  `processName = "Isolated Web Content"` (`d.processes[6].threads[0]`), not on parent
  GeckoMain. The reported times are in that content process's clock; all 20 times
  listed in `live-init-chains.json` match content-process samples **exactly**
  (0.000000 s difference), and none matches the parent clock. The six IPC intervals
  154–808 ms are content-clock intervals (`phaseA-exact-intervals.json`).
* Method: enumerate every sample in that thread whose stack contains the literal
  string frame `PContent::Msg_InitializeFamily`; symbolize all address frames via
  `phaseA-parent-symbols.json` (xul breakpadId `1E17D5D760F3980C4C4C44205044422E1`,
  xul base `0x7ff841dc0000`, identical in parent and content lib tables).
  Scripts: `scripts/reconcile_292_samples.py`, `scripts/symbolize_key_callsites.py`,
  both passed `py_precheck.py`. Evidence: `analysis/reconciliation-evidence.json`,
  `analysis/line-symbols-key-addresses.json`.

Exactly **292** content samples contain that literal frame. That count is sound. Time
range 155.7644–807.3934 ms.

## The 20 listed sample_times

`live-init-chains.json` stores only 20 `sample_times` but `counts.OTHER=292`; the 20
are simply the **first 20** of the 292 InitializeFamily samples in time order
(155.7644 … 482.8441; the 21st is 483.8942). They cover TX1 (6), TX2 (1) and the
first 13 samples of TX3 only. The single `examples.OTHER` stack is a symbolized form
of **stack 1188 at t=155.7644 (TX1)** — `AddFamilyToFontList` → `InitScriptRun<unsigned
char>` → reflow. The old report took this one TX1 example and applied its `OTHER`
label to all 292. There are only **five** distinct stacks among the 292 samples:

| TX | interval (content ms) | samples | stack id(s) | CPU delta | caller directly above InitializeFamily / IPC frame |
|---:|---|---:|---|---:|---|
| 1 | 154.8063–161.5139 | 6 | 1188 | 0.7228 ms | `gfxFontGroup::AddFamilyToFontList` |
| 2 | 429.9028–430.2758 | 1 | 1969 | 0.7918 ms | `gfxFontGroup::AddFamilyToFontList` |
| 3 | 470.0783–667.4346 | 197 | 2145 | 0.1121 ms | `gfxFontGroup::FindFontForChar` inlined `WhichPrefFontSupportsChar` |
| 4 | 718.4784–782.6493 | 64 | 2195 | 0.4936 ms | `mozilla::fontlist::Family::SearchAllFontsForChar` (parent frame `FindFontForChar` inlined `CommonFontFallback`) |
| 5 | 782.6621–782.8723 | 0 | — | 0 | none — 0.210 ms interval is below the 1 ms sample period |
| 6 | 782.8742–808.1012 | 24 | 2195 | 0.1213 ms | `mozilla::fontlist::Family::SearchAllFontsForChar` |
| **Total** | | **292** | | **2.2416 ms** | |

Call-chain counts over all 292: `InitializeFamily` 292, `AddFamilyToFontList` 7,
`FindFontForChar` 285, `SearchAllFontsForChar` 88, `ComputeRanges` 285,
`EnsureFontList`/`GetFirstValidFont` 7, `CommonFontFallback` 88,
`WhichPrefFontSupportsChar` 197. No `LoadCmaps`, `ReadCMAP` or `CreateFontFace` frame
in any of the 292 content stacks (the parent-side cmap work is a different, later
phase at 1531–1898 ms parent clock; see `p3-numeric-reconciliation.json`).

## Full/deepest relevant chains (from `frameTable`/`stackTable`/`stringTable`)

All chains share the leaf segment (leaf → root):

```
<kernel/native frames> -> ChannelSend -> gfxPlatformFontList::InitializeFamily(Family*, bool)
  -> PContent::Msg_InitializeFamily -> <caller below> -> ... -> InitScriptRun -> MakeTextRun
  -> BuildTextRunsScanner::BuildTextRunForFrames -> nsTextFrame::* -> reflow
  -> PresShell::DoFlushPendingNotifications -> nsRefreshDriver::Tick -> IPC message task
  -> TaskController -> NS_ProcessNextEvent -> MessagePump -> XRE_InitChildProcess -> (root)
```

Distinguishing segment immediately below `PContent::Msg_InitializeFamily`:

* **TX1 / stack 1188 / t=155.7644 (representative of 6 samples):**
  `gfxFontGroup::AddFamilyToFontList(Family*, StyleGenericFontFamily)`
  → `gfxFontGroup::InitScriptRun<unsigned char>` (gfxTextRun.cpp:2940, inlines
  `EnsureFontList`/`GetFirstValidFont`) → `MakeTextRun<unsigned char>` → reflow
  (`AddInlinePrefISizeForFlow`, flex `PrefISize`) on
  `http://127.0.0.1:9189/live-contributors-2026-12-13.html`.
* **TX2 / stack 1969 / t=430.0862 (1 sample):** same `AddFamilyToFontList` caller,
  `InitScriptRun<unsigned char>`, reflow via `ReflowText`/table cell.
* **TX3 / stack 2145 / t=470.9158 (representative of 197 samples):**
  `gfxFontGroup::FindFontForChar` at gfxTextRun.cpp:3601 with inline
  `WhichPrefFontSupportsChar` at gfxTextRun.cpp:4113 → `ComputeRanges<char16_t>` →
  `InitScriptRun<char16_t>` → reflow. **No `SearchAllFontsForChar` frame anywhere
  in this stack.** Line-level symbolication (`line-symbols-key-addresses.json`)
  pins the sampled PC to the preferred-font search step.
* **TX4 / stack 2195 / t=718.9445 (representative of 64 samples) and TX6 / stack 2195 /
  t=783.4572 (24 samples):**
  `Family::SearchAllFontsForChar(FontList*, GlobalFontMatch*)` at SharedFontList.cpp:517
  → `gfxFontGroup::FindFontForChar` at gfxTextRun.cpp:3647, inlines
  `CommonFontFallback` (gfxPlatformFontList.cpp:1396) / `SystemFindFontForChar` (1281) /
  `WhichSystemFontSupportsChar` (4166) → `ComputeRanges<char16_t>` →
  `InitScriptRun<char16_t>` → reflow.

## aLoadCmaps verdict per transaction

Pinned REV source (`fontipc-path-b-investigation/source/gfx/thebes`, REV `37cde21…`)
and the symbol-server build-revision files agree on the overload semantics:

* `gfxPlatformFontList.h:431-432`: `InitializeFamily(Family*, bool aLoadCmaps = false)`.
* `gfxTextRun.cpp:2120`: `AddFamilyToFontList` calls `pfl->InitializeFamily(aFamily)`
  — default **false**.
* `gfxTextRun.cpp:4117-4119` (`WhichPrefFontSupportsChar`): `InitializeFamily(fam)` —
  default **false**.
* `SharedFontList.cpp:517-518` (`Family::SearchAllFontsForChar`):
  `InitializeFamily(this, true)` — explicit **true**

Therefore:

| TX | samples | path | aLoadCmaps |
|---:|---:|---|---|
| 1 | 6 | AddFamilyToFontList | false |
| 2 | 1 | AddFamilyToFontList | false |
| 3 | 197 | FindFontForChar → WhichPrefFontSupportsChar | **false** (contradicts newer claim) |
| 4 | 64 | FindFontForChar → CommonFontFallback → SearchAllFontsForChar | true |
| 5 | 0 | no samples | n/a (claim cannot be sampled) |
| 6 | 24 | FindFontForChar → CommonFontFallback → SearchAllFontsForChar | true |

## Answers to the requested determination

1. **Old classification wrong?** Yes. It is a real classification error: generalized
   one TX1 example to all 292. 285/292 are not `AddFamilyToFontList`; 88/292 contain
   `SearchAllFontsForChar`.
2. **New classification wrong?** Partly. The two-path split (TX1/TX2 vs TX3–TX6) and
   the `aLoadCmaps` values for TX1/TX2/TX4/TX6 are right. But lumping TX3 into
   "`SearchAllFontsForChar`, `aLoadCmaps=true`" is wrong: TX3 is 197 samples, has no
   `SearchAllFontsForChar` frame, and its sampled call is the pref-font path with
   default `aLoadCmaps=false`. TX5 has zero samples, so its claim is unverifiable from
   profiling. Note this is not a data gap: the newer investigation's own raw output
   (`fontipc-path-b-dispatch-investigation/analysis/p1-content-callpath.json`, `tx3`)
   already records the caller as
   `gfxFontGroup::FindFontForChar(...) <- gfxFontGroup::WhichPrefFontSupportsChar(...)`.
   The narrative table in `content-callpath-reconciliation.md` then labelled that row
   as `SearchAllFontsForChar` / `aLoadCmaps=true` anyway — an inference error over its
   own symbolized data.
3. **Different profiles/processes?** No. Both reference the same profile and the same
   content thread; the 20 listed times match exactly and all 292 fit the same six
   content-clock intervals.
4. **Different paths at different times?** Yes — this is the underlying truth of the
   contradiction: TX1/TX2, TX3, and TX4/TX6 are genuinely different call paths. What
   is *not* true is that all 292 are the same path (old) or that TX3 is the same path
   as TX4/TX6 (new).
5. **Symbolization/filtering error?** Yes, in the old report: it symbolized only the
   single example stack and never examined the other four distinct stacks (1969,
   2145, 2195) that carry 285 of the 292 samples. The newer report also
   under-discriminated by treating every `FindFontForChar` frame as the
   `SearchAllFontsForChar` path; line-level symbolication separates them.

## Residual gap

* TX5 (782.6621–782.8723 ms) is 0.210 ms, shorter than the 1 ms profiler interval; no
  content sample exists in it (0/292). Its `aLoadCmaps=true` attribution is inferred
  from adjacent TX4/TX6 stacks, not observed.
* The `InitializeFamily` sender frame (`0x7ff842365df8`) is symbolized only to the
  function/`SendInitializeFamily` inline; the IPDL payload's `aLoadCmaps` boolean is
  not directly recorded in the profile. `aLoadCmaps` values above are derived from
  the symbolized caller + pinned source call sites, not read from a marker. The
  diagnostic markers proposed in `instrumentation/LOADCMAPS-DIAGNOSTIC-PLAN.md` would
  be needed to observe the boolean directly.
* One attempted fetch of the symbol-server build-revision source
  (`e1faf9f526…`) failed with an HTTP `IncompleteRead`; the conclusion uses the
  existing pinned-REV source plus Mozilla symbolication API line numbers already
  returned successfully (`analysis/line-symbols-key-addresses.json`).

# PATH-B-COLD-FONT-INITIALIZATION-ROOT-CAUSE.md

Investigation of the six `PContent::Msg_InitializeFamily` IPC transactions in the no-BiDi GHA cold-font capture (run `49125630223`, `cold_live_1`). All analysis is read-only with respect to original evidence; original file hashes were re-verified unchanged (see §I). No Bugzilla edits, no Gecko production changes, no optimization proposed.

---

## A. Executive conclusion

**The 294 ms GHA result is NOT parent-side font-initialization work.** Transaction-level correlation from the raw markers and the symbolized parent profile shows:

1. The six IPC durations are **6.708 / 0.373 / 197.356 / 64.171 / 0.210 / 25.227 ms** (total **294.045 ms**), decoded exactly from SplitStackMarker phase-2 (start) and phase-3 (end) rows — not from rounded prior reports.
2. For **every** transaction, **zero** parent-process samples contain `InitializeFamily`, `ReadCMAP`, `gfxPlatformFontList`, `gfxDWriteFontList`, `DirectWrite`/`DWrite`, `AddFaces`, `CreateFontFace`, or `CreateFontInstance` (§C/D). This was verified twice, including after expanding the symbol cache with the content-side addresses.
3. During the two long transactions the parent GeckoMain thread was fully occupied with **unrelated work**:
   - tx3 (197.356 ms): 194 parent GeckoMain samples, **173.775 ms CPU**, 153 samples in `js::frontend::*` / `js::Interpret` / JIT, 10 in zip/glob (`nsZipFind::FindNext`, `_shexp_match`), the remainder in browser startup and unknown/wait states.
   - tx4 (64.171 ms): 62 parent GeckoMain samples, **43.928 ms CPU**, 55 samples in JS parse/interpreter.
4. The font-related parent samples that motivated the hypothesis occur **outside** all six IPC intervals:
   - 358 `gfxDWriteFontEntry::ReadCMAP` samples on parent GeckoMain occur at **1531–1898 ms**, i.e. **723–1090 ms after** the last IPC ends at 808.101 ms — they belong to a later phase, not the 294 ms window.
   - 21 `gfxDWriteFontEntry::CreateFontFace` / `HasVariationsInternal` samples occur immediately **before** tx4 (in the tx3→tx4 gap) and a further 298 near/after tx6; none fall inside an IPC.
   - Early font-list creation (`gfxWindowsPlatform::CreatePlatformFontList`, `gfxDWriteFontList::InitSharedFontListForPlatform`) occurs in the **before-tx3** window, not during tx3.
5. The expensive IPC intervals therefore measure **content waiting on a busy browser parent main thread** while it does JS compilation/add-on and startup work — **IPC dispatch/scheduling delay**, not font enumeration, cmap reading, or font-file I/O.

**Root-cause choice (§H): 5 — IPC dispatch/scheduling identified**, with the caveat that we cannot decompose service time vs queue delay without handler-entry timestamps (§J).

**Do not use the 294 ms as a font-initialization benchmark.** The separate r1 922.91 ms interval remains historical Path A with confirmed harness contamination (BiDi polling) and is not merged here.

---

## B. Capture-method audit

Full detail: [CAPTURE-METHOD-AUDIT.md](../analysis/CAPTURE-METHOD-AUDIT.md). Summary:

- **Source**: exact workflow `font-cold.yml`, `run_cold.py`, `extract_font_metrics.py`, and both fixtures were recovered from `takomitkm/magpie` branch `ci/bug-2104915-cold-font` commit `d409767…` via `git archive` into `instrumentation/gha-repro-extract/` (never executed from there). `repro.zip` contains only profiles/metrics, no scripts.
- **Firefox**: official release **162.0 win64 en-US MSI**; `xul.dll` breakpad ID `1E17D5D760F3980C4C4C44205044422E1` (build code id `6B106691…`), release channel.
- **Command line** (`run_cold.py:30–32`): `<FF> --headless --new-instance --no-remote --profile <fresh temp profile> --screenshot <out.png> --window-size=1280,942 http://127.0.0.1:<port>/<page>`; one shot, exits after screenshot, 180 s timeout.
- **Profiler**: `MOZ_PROFILER_STARTUP=1`, interval 1 ms, requested features `cpu,js,leaf,stackwalk,responsiveness,ipcmessages,processcpu,seqstyle`, buffer 30M (normalized to 32 MiB), dump on shutdown via `MOZ_PROFILER_SHUTDOWN`. Emitted config: `js,seqstyle,stackwalk,ipcmessages,processcpu`, threads `GeckoMain/Compositor/Renderer/DOM Worker`.
- **No remote-control channel from the harness**: no WebDriver, Remote Agent listener, BiDi, CDP, or DevTools; no `script.evaluate`; no harness DOM polling. A `RemoteAgent.sys.mjs` string in one profile is the webcompat extension's `isInAutomation` check, not an active session.
- **Inside the browser**:
  - `repro.html`: static no-JS page — genuinely probe-free.
  - `live-contributors-2026-12-13.html` (the Path B page here): **page-authored JS** calls `getComputedStyle` (L656), `getBoundingClientRect` (L664/674/678), `IntersectionObserver`, `ResizeObserver`, `scrollBy`, `requestAnimationFrame`, `setTimeout` polling, plus PostHog analytics (L787). The profile confirms `Window.getComputedStyle` executed from this page script. These are **page effects, not harness/BiDi probes**, but the "no DOM probes" expectation is only true of the harness and of the repro page, not of the live page.
- **Screenshot**: Firefox's built-in `--screenshot` mode triggers the initial paint and self-exit; harness does not scroll/click/animate.
- **Verdict on interference**: harness is clean; the live page itself executes the classic probe APIs. Given the parent stacks are JS compilation of page scripts (§D), the page's own JS is the likely source of the parent work that overlaps the IPCs.

---

## C. Per-transaction timeline

Exact intervals and per-transaction parent attribution (full data: [phaseA-transaction-table.md](../analysis/phaseA-transaction-table.md), [phaseA-parent-correlation.json](../analysis/phaseA-parent-correlation.json), [phaseA-detailed-classification.json](../analysis/phaseA-detailed-classification.json)). Browser parent PID **8580**, content PID **7960**, profile interval **1 ms**.

| IPC | Start (ms) | End (ms) | Duration (ms) | Parent GeckoMain samples | GeckoMain CPU (ms) | Worker-thread samples | InitializeFamily hits | ReadCMAP hits | Other font hits |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 154.8063 | 161.5139 | 6.7076 | 7 | 6.223 | 0 | 0 | 0 | 0 |
| 2 | 429.9028 | 430.2758 | 0.3730 | 0 | 0.000 | 0 | 0 | 0 | 0 |
| 3 | 470.0783 | 667.4346 | 197.3563 | 194 | 173.775 | 611 (mostly ntdll waits) | 0 | 0 | 0 |
| 4 | 718.4784 | 782.6493 | 64.1709 | 62 | 43.928 | 248 (mostly ntdll waits) | 0 | 0 | 0 |
| 5 | 782.6621 | 782.8723 | 0.2102 | 0 | 0.000 | 0 | 0 | 0 | 0 |
| 6 | 782.8742 | 808.1012 | 25.2270 | 20 | 20.993 | 80 | 0 | 0 | 0 |

Content-side caller stacks (symbolized, [phaseA-content-caller-stacks.json](../analysis/phaseA-content-caller-stacks.json)) confirm all six are the same path:

`nsTextFrame::AddInlinePrefISizeForFlow → nsFlexContainerFrame::ComputeIntrinsicISize → ReflowInput → gfxFontGroup::FindFontForChar → gfxFontGroup::AddFamilyToFontList → gfxPlatformFontList::InitializeFamily(Family*, bool) → PContentChild::SendInitializeFamily → mozilla::ipc::IProtocol::ChannelSend → PContent::Msg_InitializeFamily`.

**Resolution limitation**: the 1 ms profiler interval cannot resolve tx2 (0.373 ms) and tx5 (0.210 ms) — they are shorter than one sample period. For tx6 (25.2 ms) only 20 GeckoMain samples exist; still, none are font functions. The 358 ReadCMAP samples at 1531–1898 ms are 700+ ms removed from any transaction and cannot be responsible for the 294 ms.

Comparison with equal-duration windows immediately before/after each transaction ([phaseA-parent-correlation.json](../analysis/phaseA-parent-correlation.json)) shows no font function inside transactions, while font functions appear in adjacent windows: `gfxWindowsPlatform::CreatePlatformFontList` before tx3; `gfxDWriteFontEntry::CreateFontInstance`/`CreateFontFace`/`HasVariationsInternal` (21 samples) after tx3 / before tx4. This is a temporal boundary, not an IPC-internal cost.

---

## D. Parent-side execution attribution

| Transaction | Parent GeckoMain categories (sample counts) | Interpretation |
|---|---|---|
| 1 | `js_parse_or_jit`=7 | Parent compiling page JS |
| 2 | (no sample; < 1 ms) | Unresolved by 1 ms sampling |
| 3 | `js_parse_or_jit`=153, `other`=18, `zip_or_glob`=10, `browser_startup_other`=7, `unknown_or_wait`=6 | 173.775 ms CPU, ~0.896 ms CPU per 1 ms sample (near 100% busy) in JS parse/JIT and startup work |
| 4 | `js_parse_or_jit`=55, `other`=4, `browser_startup_other`=2, `zip_or_glob`=1 | 43.928 ms CPU, mostly `js::Interpret` and JS property work |
| 5 | (no sample; < 1 ms) | Unresolved by 1 ms sampling |
| 6 | `js_parse_or_jit`=11, `other`=6, `browser_startup_other`=3 | 20.993 ms CPU, mixed browser/IPC work |

Parent worker threads (Renderer, WinCompositor, Compositor, DOM Worker) show samples throughout but near-zero CPU (dominant leaf `0x7ff898045ea4` / `0x7ff895c3ad04`, typical ntdll waits). They are not doing font work either.

All 394 parent font-related samples in the whole profile were mapped to nearest transaction ([phaseA-font-sample-map.json](../analysis/phaseA-font-sample-map.json)):

| Function | Samples | Thread | Time range | Position vs IPCs |
|---|---:|---|---|---|
| `gfxDWriteFontEntry::CreateFontFace` | 319 | GeckoMain | 693–1898 ms | 21 near tx4 (but outside), 298 near/after tx6 |
| `gfxDWriteFontEntry::ReadCMAP` | 60 | GeckoMain | 1531–1898 ms | All after tx6 (723–1090 ms later) |
| `gfxWindowsPlatform::InitAcceleration` / other startup | 11 | GeckoMain | ~424–441 ms | Around tx2, outside |
| `gfxPlatformFontList::FontPrefs::Init`, `GetDWriteSystemFonts`, bundled enumerator | 4 | GeckoMain | before tx3 | Outside |

**Note on the earlier "358 global ReadCMAP hits"**: those are all parent GeckoMain samples at 1.5–1.9 s, on a later code path; the count says nothing about the 294 ms IPCs. **Note on "24 global InitializeFamily hits"**: `InitializeFamily` samples in the profile are content-side sender stacks, not parent handler invocations, and the six IPCs are independently counted from markers.

---

## E. Exact family identity

**Not available from the existing evidence.** The IPC markers are `StackMarker` pairs carrying only the name `PContent::Msg_InitializeFamily`; they do not carry family index, family name, generation, or `aLoadCmaps`. The content-side marker stacks show the caller path but no family argument values. The live page's CSS family declarations are candidates, not per-transaction attribution; no specific family name is claimed.

Source-verified logging (§[SOURCE-RECEIVER-AND-CMAPS.md](../analysis/SOURCE-RECEIVER-AND-CMAPS.md), §"Existing logging") already exposes `(shared-fontlist) family %u (%s)` at `SharedFontList.cpp:1056` and `(fontlist-cmap)` lines at `gfxDWriteFontList.cpp:569–571`, but neither carries generation, request id, or the five required timestamps. A minimal diagnostic instrumentation plan with stable `request_id` and all requested fields is provided in [DIAGNOSTIC-PLAN.md](../instrumentation/DIAGNOSTIC-PLAN.md); it is a plan only, not applied.

---

## F. `aLoadCmaps` semantics (source-verified at REV `37cde210054934bf909a7b6bb83a4c3e51441d0f`)

Full call graph, exact line ranges, and 33 verified SHA-256 hashes: [SOURCE-RECEIVER-AND-CMAPS.md](../analysis/SOURCE-RECEIVER-AND-CMAPS.md). Key points:

- Parent receiver: **`ContentParent::RecvInitializeFamily`**, `dom/ipc/ContentParent.cpp:5732–5739` (declaration `ContentParent.h:1182–1184`), on the **browser-process PContent IPDL main worker thread / GeckoMain**; no custom thread dispatch.
- Call chain: `ContentParent::RecvInitializeFamily` → `gfxPlatformFontList::PlatformFontList()` → `gfxPlatformFontList::InitializeFamily(uint32 generation, uint32 familyIndex, bool aLoadCmaps)` (`gfxPlatformFontList.cpp:3207–3228`) → validation (`GetGeneration() != aGeneration`, shutdown, `aFamilyIndex >= NumFamilies()`) → `InitializeFamily(fontlist::Family*, bool)` (`gfxPlatformFontList.cpp:1962–2018`).
- **IPDL has no default** for the boolean: `sync InitializeFamily(uint32_t aGeneration, uint32_t aFamilyIndex, bool aLoadCmaps);` (`PContent.ipdl:1544–1545`). The parent generation overload also has no default (`gfxPlatformFontList.h:433–434`). **The pointer overload defaults to `false`** (`gfxPlatformFontList.h:426–432`). The content call site in `gfxTextRun.cpp:2120` uses that default; `SharedFontList.cpp:509–521` calls with explicit `true` for `SearchAllFontsForChar` fallback.
- `aLoadCmaps=true` controls **eager per-face cmap loading and family-cmap aggregation inside the same synchronous request**: during DirectWrite face enumeration (`gfxDWriteFontList.cpp:1494–1515`, calls `gfxFontUtils::ReadCMAP`), and on already-published faces (`gfxPlatformFontList.cpp:1995–2006`, calls `fe->ReadCMAP()`), followed by `Family::SetupFamilyCharMap` (`gfxPlatformFontList.cpp:2013–2015` → `SharedFontList.cpp:638–705`).
- Face enumeration occurs **only** when the family is uninitialized (`gfxPlatformFontList.cpp:1984–1988`). If already initialized and `aLoadCmaps=false`, the handler returns immediately; if `aLoadCmaps=true`, it loads only missing face cmaps and may be a fast no-op when everything is present.
- Separate **async** operations (`SetCharacterMap`, `SetupFamilyCharMap`, `StartCmapLoading`, PContent.ipdl:1547–1613) exist and must not be conflated with the sync `InitializeFamily` request.
- The receiver *can* trigger `ReadCMAP` in source, but the runtime evidence shows it did not do so inside any of the six transactions.

Caveat: a complete Firefox 162 checkout was not available; the analysis uses exact-REV files verified against `REV.txt`, the REV manifest, and per-file SHA-256. `gfxFontGroup.cpp` at REV was unavailable and excluded; content-side entry was traced through `gfxTextRun.cpp` and `SharedFontList.cpp`.

---

## G. Cold/warm comparison

The GHA workflow runs **three sequential Firefox processes in the same `windows-latest` job VM per case**, each with a fresh profile (`font-cold.yml` loop lines 58–64). Thus "cold" applies only to run 1 at the OS level; runs 2–3 are OS-warm despite fresh profiles.

Exact intervals for all six archived profiles ([phaseD-all-intervals.json](../analysis/phaseD-all-intervals.json)):

| Trial | VM / OS cache state | Firefox profile | IPC count | Total IPC wall | Max IPC | Parent font hits inside IPCs | GeckoMain CPU inside IPCs |
|---|---|---|---:|---:|---:|---:|---:|
| GHA `cold_live_1` | GHA VM, **OS-cold first process** | fresh | 6 | **294.045 ms** | **197.356 ms** | 0 | 238.7 ms (sum tx1+3+4+6) |
| GHA `cold_live_2` | same GHA VM, **OS-warm** | fresh | 6 | 4.631 ms | 1.441 ms | 0 | ~2 ms |
| GHA `cold_live_3` | same GHA VM, **OS-warm** | fresh | 5 | 4.325 ms | 1.576 ms | 0 | ~2 ms |
| GHA `cold_repro_1` | GHA repro VM, OS-warm after run 1 | fresh, no-JS page | 1 | 1.983 ms | 1.983 ms | 0 | not symbolized |
| GHA `cold_repro_2` | same repro VM | fresh, no-JS page | 1 | 4.257 ms | 4.257 ms | 0 | not symbolized |
| GHA `cold_repro_3` | same repro VM | fresh, no-JS page | 1 | 0.282 ms | 0.282 ms | 0 | not symbolized |
| Local `local_live_1` | this machine, OS-warm | fresh, exact GHA script | 6 | 49.457 ms | 27.974 ms | 0 | ~0.4 ms |
| Local `local_live_2` | this machine, OS-warm | fresh, exact GHA script | 6 | 39.053 ms | 16.562 ms | 0 | ~0.9 ms |
| Local `local_live_3` | this machine, OS-warm | fresh, exact GHA script | 6 | 67.436 ms | 33.354 ms | 0 | ~0 ms |

Local trials were run with the exact GHA capture script, page fixture, and Firefox 162.0, but are **not directly comparable** to GHA: the page's analytics requests timed out on this machine (Firefox exits at 8–14 s vs GHA 3 s), and this machine's OS font cache has long been warm. They still corroborate the key finding: **zero font samples inside any IPC**.

**Determination**: the dominant variation is **per process/first-run on the VM**, not per font family, per profile, or per page. A fresh Firefox profile does not imply a cold Windows font subsystem. Three truly independent OS-cold trials would require three fresh VMs/GHA jobs; only one archived OS-cold trial exists (§J). No WPR/WPA/ETW capture is available in the archived evidence, so file-I/O attribution inside IPCs cannot be made.

---

## H. Root-cause assessment

**Choice 5 — IPC dispatch/scheduling identified.**

- Source-level possibility: font enumeration/cmap loading is in the receiver's call chain (§F), and the profile contains 358 ReadCMAP samples — but transaction-level correlation eliminates both as causes of the 294 ms (§C/D).
- Runtime sample evidence: parent GeckoMain is ~85–100% busy in JS parsing/compilation and browser startup work during the long IPCs, with zero font stacks inside them.
- Runtime marker evidence: the six IPC markers are synchronous content waits; no parent-side font marker falls inside them.
- Direct timing evidence: parent CPU delta 173.775 ms in a 197.356 ms transaction (tx3), 43.928 ms in 64.171 ms (tx4), all attributed to JS/startup stacks.
- The most precise statement: the content process blocks in sync IPC while the browser parent main thread is busy with unrelated work; the 294 ms is a **parent main-thread queueing/reply delay**, not font initialization. Without handler-entry/reply timestamps, service time and queue delay cannot be split (§J).

Explicitly rejected for the 294 ms: (1) parent-side font-face enumeration, (2) cmap reading/processing, (3) font-file I/O, (4) lock/serialization, (6) multiple causes. Each would require font stacks inside the transactions, which are absent.

---

## I. Evidence and reproducibility

**Original evidence (unchanged; SHA-256 inventory: [original-evidence-inventory.json](../evidence/original-evidence-inventory.json), 1017 entries; spot re-verification `MATCH` for `profile-cold_live_1.json`, `profile-runr1.json`, `FINAL-VERDICT.md`, `phase5-gha-audit.md`):**

- Profiles: `artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_{1,2,3}.json`, `font-cold-repro/profile-cold_repro_{1,2,3}.json`.
- `live-init-chains.json`, `live-symbolized.json`, `repro-symbolized.json`, `metrics-summary.json`, `run-*.json`, `repro.zip`.
- Prior workspaces: `.tmp/fontipc-investigation-a/`, `.tmp/fontipc-parent-investigation/`, `.tmp/fontipc-harness-control/`.

**New analysis outputs (all in this workspace):**

| File | Contents |
|---|---|
| `analysis/phaseA01-topology.txt` | Profile topology and raw marker rows |
| `analysis/phaseA-exact-intervals.json` | Exact per-profile IPC intervals |
| `analysis/phaseA-parent-correlation.json` | Per-transaction, per-thread parent sample/CPU/tag data |
| `analysis/phaseA-parent-symbols.json` | 1809 symbolized xul addresses (Mozilla symbolication API v5) |
| `analysis/phaseA-detailed-classification.json` | Parent GeckoMain sample categories inside each transaction |
| `analysis/phaseA-font-sample-map.json` | All 394 parent font samples mapped to nearest IPC |
| `analysis/phaseA-content-caller-stacks.json` | Symbolized content-side caller stacks at the six IPCs |
| `analysis/phaseA-transaction-table.md` | Compact Phase A table |
| `analysis/phaseD-all-intervals.json` | All six GHA profiles' IPC intervals |
| `analysis/CAPTURE-METHOD-AUDIT.md` | Exact workflow/capture verification |
| `analysis/SOURCE-RECEIVER-AND-CMAPS.md` | Source receiver/cmap call graph at pinned REV |
| `instrumentation/DIAGNOSTIC-PLAN.md` | Minimal instrumentation plan (not applied) |
| `instrumentation/gha-repro-extract/` | Sources recovered via `git archive` (never executed) |
| `captures/warm/` | Three local no-BiDi warm trials with run/profile JSONs |
| `scripts/phaseA*.py`, `scripts/phaseD*.py`, `scripts/inventory_sha256.py`, `scripts/verify_original_hashes.py` | All analysis scripts (prechecked with `py_precheck.py` before running) |

**Reproduction** (read-only against originals):

1. `python scripts/inventory_sha256.py` → SHA-256 manifest.
2. `python scripts/phaseA01_topology.py` → topology and raw marker rows.
3. `python scripts/phaseA02_correlate.py` → symbolization (needs proxy `127.0.0.1:7897` for Mozilla symbolication API) and per-transaction correlation.
4. `python scripts/phaseA03_detail.py`, `phaseA04_font_map.py`, `phaseA05_content_caller.py` → detailed classification.
5. `python scripts/phaseD_intervals.py` → all-profile interval decode.
6. The source receiver report lists exact REV file paths and hashes for independent verification.

---

## J. Remaining uncertainty

1. **No parent handler-entry/reply timestamps.** We can show the parent is busy with non-font work and that the reply arrives when the IPC ends, but cannot decompose the 197 ms into "queued behind JS" vs "handler not scheduled" precisely. Smallest additional experiment: instrument `ContentParent::RecvInitializeFamily` with the diagnostic plan's `request_id`, `parent_receive`, `receiver_entry`, `initialization_start/end`, `reply` markers on a diagnostic build at REV (§F/[DIAGNOSTIC-PLAN.md](../instrumentation/DIAGNOSTIC-PLAN.md)) and re-run the no-BiDi capture.
2. **One OS-cold trial only.** Three independent cold trials require three fresh GHA `windows-latest` jobs (single-job sequential loop cannot provide them). The resource was not available in this session; no workflow was triggered.
3. **Family identity unavailable.** Needs the instrumentation above (family index/name/generation/aLoadCmaps) or a modified fixture that logs the resolved families; the current markers carry none of these.
4. **Local trials are network-contaminated.** The live page's external analytics time out locally; GHA has different network timing. They corroborate the zero-font-inside-IPC finding but do not reproduce the 294 ms magnitude.
5. **ETW/IO**: no WPR/WPA traces exist in the evidence; file-I/O and hard-fault attribution inside IPCs is unmeasured. Source-level possibility remains, but parent samples show no font-file stacks inside the transactions.

The single most valuable next measurement is the instrumented diagnostic build with the six markers per request; it would resolve items 1 and 3 simultaneously without requiring a Gecko optimization.

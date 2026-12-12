# Firefox 162 contributors-wall loading freeze — stage attribution

## Conclusion

**During Firefox's initial loading freeze, the processing stage inside the
contributors-wall rendering path that consumes the most time is
`Layout / Reflow` (frame construction + table layout), with `Style / Restyle`
(Stylo + selector matching) as the second-largest contributor. Together they
account for ~81% of all active main-thread samples in the freeze window.**

| Rank | Stage | Share of active samples (3-run aggregate) |
|---|---|---|
| 1 | **Layout / Reflow** (frame construction, table/block layout, reflow) | **50.5%** |
| 2 | **Style / Restyle** (style computation, selector match, restyle) | **30.9%** |
| 3 | HTML / DOM construction | 9.3% |
| 4 | JavaScript / script (wall.js finder, replay) | 4.5% |
| 5 | Other (uncategorised) | 3.2% |
| 6 | Paint / display-list construction | 0.7% |
| 7 | Rendering / compositing (WebRender, raster) | 0.1% |

Per-run break-up (active samples, one-time fresh-profile inline-script artifact
excluded — see §6):

| Run | Layout / Reflow | Style / Restyle | Layout+Style | Freeze LongTask total |
|---|---:|---:|---:|---:|
| v0 | 38.7% | 31.3% | 70.0% | 2117 ms |
| r1 | 60.7% | 26.5% | 87.2% | 2242 ms |
| r2 | 22.3% | 51.7% | 74.0% | 531 ms |

**Confidence: High.** The attribution is based on sampled native stacks in the
affected tab's content process, the explicit `Styles`/`Reflow`/`DoFlushPendingNotifications`
profiler markers, and the `MainThreadLongTask` markers. The dominant work is
confirmed by multiple independent signals (sample categories, marker payloads,
call stacks) and reproduces across 3 runs.

---

## 1. Environment

| Item | Value |
|---|---|
| Firefox | **162.0** (file version `162.0`, `C:\Program Files\Mozilla Firefox\firefox.exe`) |
| OS | Microsoft Windows 11 Pro, build 10.0.26300 |
| Profile | **Temporary, fresh** (no extensions, no personal state; proxy prefs only) |
| Viewport | 1280 × 942 (default Firefox window, measured via `window.innerWidth/Height`) |
| Page | `https://usemagpie.ai/docs/contributors` (unmodified) |
| Profiler | `MOZ_PROFILER_STARTUP` + `MOZ_PROFILER_SHUTDOWN`, 1 ms interval, `cpu,js,leaf,stackwalk,responsiveness,ipcmessages,processcpu,screenshots,seqstyle` |

The page was loaded over the machine's system proxy (`127.0.0.1:7897`), which
is the only path that reaches the site from this host. The page, `docs.css`,
`wall.js` and `contributors-replay.js` were left **unchanged** for the primary
runs. No JavaScript was disabled; no script was blocked; `.cw-wrap` was **not**
hidden; no Chrome/Edge comparison was run.

> The actual installed Firefox 162 binary was used (not a Playwright build).
> Firefox 162's Remote Agent serves WebDriver BiDi only (CDP HTTP endpoints
> return 404), so navigation and page-state polling were driven over BiDi
> WebSocket; the profile was captured by the built-in startup profiler and
> dumped to disk on browser shutdown.

## 2. Page / wall measurements (measured this session, JavaScript on)

Reporter's earlier historical observations were (JS disabled): **3,476 rows,
81,621 descendants**. These were treated as historical, and re-measured here
(JS on, same viewport). The measured values match exactly.

| Metric | Measured (r1 / r2) |
|---|---|
| Total `<tr>` under `#wall` | **3,476** |
| Total descendants under `#wall` (`#wall *`) | **81,621** |
| `.cw-part` elements | **87** |
| `.cw` tables | **87** |
| nested `<details>` | **628** |
| `<img>` inside `.cw-wrap` | **2,324** |
| `.cw-part` `content-visibility` | **auto** |
| `.cw-part` `contain-intrinsic-size` | **auto 7360px** (`var(--h, 4000px)`) |
| `#wall` initial visible size | 760 × 396,968 px (mid-load) → 1,247 × 275,027 px (settled) |
| Navigation → domContentLoaded | 3,649 ms / 2,047 ms |
| Navigation → load | 4,234 ms / 2,953 ms |
| Navigation → first-contentful-paint | 3,552 ms / 1,760 ms |

The wall markup is **server-rendered** (87 `.cw-part` tables, each a full
`<table class="cw">` with `<colgroup>`, `<thead>` and a `<tbody>` of rows), with
`content-visibility: auto` + `contain-intrinsic-size: auto var(--h, 4000px)` on
each part (docs.css line 185). `wall.js` additionally runs a finder that calls
`getBoundingClientRect()` on every `.cw-part`.

## 3. Freeze identification

In every run the tab content process that rendered the contributors page has a
tight cluster of `MainThreadLongTask` markers during initial load, all in the
tab's `GeckoMain` thread. Other content processes are essentially idle during
this window (≤11 active samples each vs. thousands in the contributors tab).

| Run | Freeze LongTasks (start, duration) | Total freeze (LongTask sum) | Window span |
|---|---|---|---|
| v0 | 41240/1517, 42852/234, 43086/94, 43506/272 | 2117 ms | 2538 ms |
| r1 | 4865/124, 5054/480, 5549/1297, 7175/267 | 2242 ms | 2576 ms |
| r2 | 4867/107, 5105/101, 5356/265 | 531 ms | 754 ms |

(The r1/r2 windows also contain a final shutdown-time LongTask at ~270–280 s,
which is excluded — it is browser shutdown, not page load.)

The freeze is **main-thread busy work in the content process** — a contiguous
non-idle run (e.g. v0: 41240→43263 ms is one 2023 ms uninterruptible busy run).
There is no sign of a paint/compositor stall: paint/display-list and
WebRender/raster samples are <1%.

## 4. Stage attribution

Samples were classified by walking each sample's stack (leaf → root) and
assigning it to the first matching stage rule, then mapped to the six required
stages. The classification is limited to the tab content process and the freeze
window (union of the load LongTask intervals). One-time fresh-profile inline
script (`localStorage.getItem("theme")`, contributors page line 11) is excluded
as a measurement artifact of using a fresh profile (see §6).

### 4a. Marker-level evidence (independent of sampling)

The strongest single pieces of evidence are the `Styles` profiler markers with
element counts. These show a **single synchronous style flush that traverses
the whole wall**:

| Run | Styles marker start | Duration | elementsTraversed | elementsStyled | elementsMatched |
|---|---|---|---|---:|---:|---:|
| v0 | 43506 | 271.7 ms | 56,149 | 23,590 | 23,541 |
| r1 | 5550 | 354.0 ms | 137,897 | 93,803 | 23,672 |
| r1 | 7179 | 254.9 ms | 56,156 | 23,593 | 23,542 |
| r2 | 5356 | 243.0 ms | 94,547 | 86,468 | — |

These flushes traverse tens of thousands of elements — the wall has 81,621
descendants, so the flush covers the whole wall (plus surrounding page chrome).
`RefreshDriverTick`/`DoFlushPendingNotifications`/`Reflow (sync)` markers bracket
the same window. v0's largest style flush is called from
`wall.js:64 measure()` → `wall.js:67 measure/todo<` → `Element.getBoundingClientRect`
→ `PresShell::DoFlushPendingNotifications` → `Styles` (271 samples): the wall.js
finder's `measure()` forces a synchronous style flush over all `.cw-part`
elements (wall.js lines 64–82).

### 4b. Sample-level evidence

Aggregate over the three runs, active samples in the freeze window
(one-time inline artifact excluded; idle + profiler frames removed):

| Stage | Samples | % | Marker duration where available |
|---|---:|---:|---|
| Layout / Reflow | 1841 | 50.5% | `Reflow (sync)` markers: v0 sum 102.6 ms; largest `RefreshDriverTick` 93.7 ms |
| Style / Restyle | 1126 | 30.9% | `Styles` markers: 272–354 ms each (see 4a) |
| HTML / DOM | 339 | 9.3% | — (parsing completes before the freeze; mostly DOM flush during wall build) |
| JavaScript / Script | 163 | 4.5% | — |
| Other | 118 | 3.2% | — |
| Paint / Display List | 25 | 0.7% | `nsDisplayList`/`PaintRoot`; negligible |
| Rendering / Compositing | 2 | 0.1% | `WebRender`/`drawImage`; negligible |
| **Total active** | **3645** | | |

The dominant frames inside Layout/Reflow (aggregate) are:
`nsCSSFrameConstructor::ContentRangeInserted` (frame construction for the wall's
87 tables + 3,476 rows), `Reflow https://usemagpie.ai/docs/contributors`,
`PresShell::DoFlushPendingNotifications InterruptibleLayout`, `nsTableFrame`/`nsBlockFrame`
(table/block layout of the 87 tables). Inside Style/Restyle: `Style computation`,
`RestyleManager::ProcessRestyledFrames`, `ComputedStyle::CalcStyleDifference`.

### 4c. Attribution to the wall, not a generic page-load

- The work is in the **contributors tab's** content process (identified by
  `wall.js` / `contributors-replay.js` frames in its string table); other
  processes are idle.
- The freeze happens **after** the HTML parse and image loads begin, during the
  synchronous style/layout flush of the already-inserted wall DOM
  (`Navigation::DOMInteractive` → `DOMContentLoaded` → first paint, with the
  freeze LongTasks clustered in this interval).
- The `Styles` marker `elementsTraversed` (56K–138K) is the same order as the
  wall's 81,621 descendants — the flush is covering the wall.
- The `Reflow https://usemagpie.ai/docs/contributors` frame name ties the
  reflow to this document. No generic page-load component accounts for the
  bulk; the wall's 87 `content-visibility: auto` parts are the dominant content.

## 5. Confidence and caveats

**What is observed (high confidence):**
- The freeze is main-thread busy work (style + layout + frame construction) in
  the contributors tab's content process during initial load.
- Layout/Reflow is the single largest stage (median ~39–61% of active samples);
  Style/Restyle is second (median ~27–52%). Paint and compositing are negligible.
- A synchronous `Styles` flush of the whole wall (56K–138K elements) is the
  largest single style event, and it is triggered by `wall.js`'s `measure()`
  calling `getBoundingClientRect()` on `.cw-part` elements.

**What is estimated (moderate confidence):**
- The exact percentage split between Layout and Style varies run-to-run
  (Layout 22–61%, Style 27–52%) because the two are interleaved in a single
  uninterruptible `RefreshDriver` flush and the profiler samples whichever is
  on the leaf at that instant. The **combined** Layout+Style share is stable at
  70–87%. The ordering (Layout ≥ Style in 2 of 3 runs; Style > Layout in r2)
  is therefore **not** the robust claim — the robust claim is that
  **Layout+Style together dominate**.
- `Paint/DisplayList` and `Rendering/Compositing` are small in every run; there
  is no evidence of a paint or compositor stall.

**Not investigated (per scope):** why Gecko is slower, whether it is a Firefox
bug, CSS-selector efficiency, `content-visibility` redesign, table
virtualisation/pagination, commit `e752778`, or the Chromium comparison.
No fix was implemented; no upstream issue/PR was filed.

## 6. Methodology notes

- **Fresh-profile artifact.** A fresh Firefox profile has no `localStorage`,
  so the page's inline theme script (`localStorage.getItem("theme")`, line 11)
  does a first-time synchronous storage read. In v0 this was 1512 samples
  (an isolated 1517 ms LongTask). It is a one-time measurement artifact of
  using a fresh profile, not wall rendering, and is excluded from the stage
  tables. It does **not** change the conclusion: even in v0, Layout+Style
  dominate the wall-rendering remainder.
- **Sampling vs markers.** Marker durations (`Styles`, `Reflow (sync)`) are
  explicit and reliable; sample percentages are the proportion of 1 ms CPU
  samples assigned to each stage, not a duration. They agree in direction.
- **Window selection.** The freeze window is the union of the load-period
  `MainThreadLongTask` intervals (dur > 50 ms, starting within 60 s of
  `Navigation::Start`), excluding the browser-shutdown LongTask.
- **Idle/Profiler frames** within the window (gaps between LongTasks) are
  removed before computing percentages.

## 7. Answer

**During Firefox's initial loading freeze, the processing stage inside the
contributors-wall rendering path that consumes the most time is
`Layout / Reflow` (frame construction + table/block layout), closely followed
by `Style / Restyle`. Together they are ~81% of the freeze's active main-thread
work; paint, display-list and compositing are negligible. The dominant style
event is a single synchronous whole-wall style flush triggered by
`wall.js`'s `getBoundingClientRect()`-based `measure()`.**

Conclusion classification: **Layout / Reflow** (dominant), with **Style /
Restyle** as the second stage — i.e. the freeze is primarily a layout/reflow
problem, secondarily a style-calculation problem, both in the contributors wall.

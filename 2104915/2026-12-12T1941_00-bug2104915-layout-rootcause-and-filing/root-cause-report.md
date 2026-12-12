# Firefox contributors-wall bottleneck — source-level root cause report

Repository: `yetone/magpie` · Fork: `takomitkm/magpie`
Date: 2026-12-12
Scope: source-level investigation and remediation design **only**. No production
file was edited, no CSS/HTML generation changed, no issue/PR opened, nothing
pushed.

---

## 0. Source provenance (verified against actual artifacts)

The browser captures were taken against a live site at
`https://usemagpie.ai/docs/contributors`. The captured fixtures were compared
against the git history of `yetone/magpie` (this checkout). **Both `wall.js`
and `docs.css` captured by the Firefox harness are byte-identical to commit
`e752778cf6aef2f9f809739b1d462059941635ee`** ("site: the contributors list shows
each person's count of changes, most first (canlee886 on X)", 2026-12-05).

| Fixture (captured) | SHA-256 (md5 shown) | Matches git revision |
|---|---|---|
| `wall.js` | `b1b2ddc13b2e146d5182e1c1d79abbc2` | `e752778c` — byte-identical |
| `docs.css` | `60b486e8a972e4327aad71c6f0789e1f` | `e752778c` — byte-identical |

- `wall.js` at `e752778c` = `b1b2ddc…`; at `cfe15b35fe`/`107d2dd3b3`/
  `903ead17ac` it is **also** `b1b2ddc…` (unchanged after `e752778c`).
- `docs.css` at `e752778c` = `60b486e…`; at `cfe15b35fe` = `4d8b8a6…`;
  at `107d2dd3b3`/`903ead17ac` = `8fcea53…`. **`e752778c` is the only commit
  in the entire history where both fixtures match.** The captured page
  therefore corresponds to deployment state `e752778c`, not to the current
  `diagnose/edge-wall-comparison` HEAD (`3b985e6a`), which does not even
  contain `site/public/wall.js`.
- `site/public/docs/contributors.html` at `e752778c` is 13,856 bytes (the
  static server-rendered template). The captured `contributors-page.html`
  (3,593,677 bytes) is the **post-JS rendered DOM** of the same page — it is
  not a source file, and no git source matches it (expected). All source
  analysis below uses `e752778c`'s exact `wall.js`/`docs.css`/`credits.mjs`/
  `worker.js`.

**This is the revision the traces measure.** No newer source revision was
analyzed in place of the traced one.

---

## A. Exact Firefox call chain — what forces the expensive style flush

### A1. The wall.js code path (the confirmed JavaScript-enabled cost)

All source lines below are from `site/public/wall.js` @ `e752778c`
(identical to the captured fixture).

The finder runs `measure()` after load and after scroll (`later()`,
wall.js:89–91) and after a resize (`ResizeObserver`, wall.js:93–101):

```js
// wall.js:64-82
function measure() {
  if (busy) return;
  const y0 = top();                                                        // :66  getComputedStyle(documentElement).scrollPaddingTop  -> READ (style)
  const todo = parts.filter((p) => p.w !== width && !p.el.hidden && !p.cut
      && p.el.getBoundingClientRect().bottom <= y0).reverse();             // :67  getBoundingClientRect() on EVERY .cw-part  -> READ (geometry)
  if (!todo.length) return;
  busy = true;
  let i = 0;
  const step = () => {
    const t = performance.now(), y = top();                                // :72  READ (style) again
    while (i < todo.length && performance.now() - t < 6) {
      const p = todo[i++];
      if (p.w === width || p.el.hidden || p.cut) continue;
      const next = p.el.nextElementSibling;
      const at = next && next.getBoundingClientRect().top;                 // :77  READ (geometry) of NEXT part
      hold(p);                                                             // :78  classList.add("cw-drawn")  -> WRITE (class -> content-visibility: visible)
      p.w = width;
      if (next && p.el.getBoundingClientRect().bottom <= y) {              // :81  READ (geometry) again
        const d = next.getBoundingClientRect().top - at;                   // :81  READ (geometry) again
        if (Math.abs(d) >= .5) scrollBy(0, d);                             // :81  WRITE (scroll)
      }
    }
    if (i < todo.length) setTimeout(step, 50);
    else { busy = false; later(); }
  };
  step();
}
```

### A2. What the Firefox Profiler actually shows (from the raw profiles)

I analyzed the raw profiles directly (`profile-runv0.json`,
`profile-runr1.json`, `profile-runr2.json`) — the marker-attached stacks and
the sample stacks — rather than relying on the summarized report. Two distinct
triggers of the large `Styles` flush exist across the three runs, and they must
not be conflated:

**Run v0 — the clean, decisive evidence.** v0 is the run where the capture
harness's polling probe never got to run (the main thread was busy; all 156
`script.evaluate` polls in `timings-runv0.json` returned `null`). In v0 the
wall.js code is the *only* JS on the stack during the flush:

```
Styles  t=43505.78  dur=271.7ms  elementsTraversed=56,149  elementsStyled=23,590
  └─ DoFlushPendingNotifications  (marker-attached stack, leaf→root)
       0  Element.getBoundingClientRect
       1  measure/todo< (https://usemagpie.ai/wall.js:67:31)
       2  js::RunScript
       3  filter (self-hosted:145:21)
       6  measure (https://usemagpie.ai/wall.js:64:19)
      10  setTimeout handler
```

This is a **single synchronous style flush over 56,149 elements, forced by
`measure()`'s `parts.filter(... getBoundingClientRect().bottom ...)` at
wall.js:67**. The 271 samples in the freeze window whose stack contains
`getBoundingClientRect` are **all** attributed to `measure/todo<` (wall.js:67)
— 271/271. The 271.7 ms flush is **100% wall.js-measure-attributed** in v0.

**Runs r1 and r2 — a different trigger.** In r1/r2 the capture harness's own
polling probe (`.wallrect<` in the inline `script.evaluate` of
`run_capture.py:140`, which calls `document.getElementById("wall")
.getBoundingClientRect()` every 0.4 s) is the dominant JS on the stack, and
**wall.js `measure()` is not on the stack at all during the big flush**:

| Run | Samples w/ `.wallrect` probe | Samples w/ `wall.js` `measure()` | wall.js leaf frames present |
|---|---|---|---|
| v0 | 0 (probe never ran) | **271** (`measure/todo<` @ :67) | `measure/todo<` (271) |
| r1 | **455** | **0** | `wall.js:10:11`, `rowKeys`, `norm` (search `run()`, not measure) |
| r2 | 90 | 0 | `wall.js:10:11`, `rowKeys`, `norm` (search `run()`, not measure) |

> The summary report's §4a line "v0's largest style flush is called from
> `wall.js:64 measure()`" is **correct for v0**. Its extension of the same
> attribution to r1/r2 (the 354 ms and 243 ms flushes) is **not supported by
> the raw profiles** — in r1/r2 those flushes are driven by the capture
> harness's `#wall` geometry probe (and, in r1's 354 ms case, the marker's
> attached stack is `PContent::Msg_RebuildFontList → font-info-updated`).
> The r1/r2 wall.js samples are the **search filter** (`run()` →
> `rowKeys`/`norm`), which is a *different* wall.js function. This does not
> change the conclusion about the wall.js code path; it means the strongest
> *single-run* proof of the `measure()`→flush link is v0.

### A3. The sequence of reads and writes (read-after-write / write-after-read)

In wall.js:64–81, on **every** `measure()` invocation, for **every** part:

1. **WRITE (class)** — `hold(p)` at :78 does `classList.add("cw-drawn")`,
   which via docs.css:187 sets `content-visibility: visible` on that part.
2. **READ (geometry)** — immediately after, :81 calls
   `p.el.getBoundingClientRect().bottom` and
   `next.getBoundingClientRect().top`. **This is the write-after-read
   (actually read-after-write) pair that forces the flush**: the class write
   invalidated style for that part's subtree; the geometry read forces Gecko
   to flush that invalidation synchronously (`DoFlushPendingNotifications`).

The filter's `getBoundingClientRect()` at :67 is the **first** geometry read
of each `measure()` call and is the one whose flush covers the *whole wall* in
v0 (56,149 elements). The :77/:81 reads happen *after* the :78 class write and
are the *incremental* per-part flushes (Edge sees these as 87 tiny
`Document::UpdateStyleAndLayout`, one per part — see §C).

Per `measure()` call in the recorded window:

| Operation | Where | Count per call | Kind |
|---|---|---|---|
| `getComputedStyle(documentElement).scrollPaddingTop` | :59 (`top()`) | 1–2 | style read |
| `parts.filter(... getBoundingClientRect().bottom ...)` | :67 | 1 (over all 87 parts) | **whole-wall geometry read** |
| `next.getBoundingClientRect().top` | :77 | up to 87 | per-part geometry read |
| `classList.add("cw-drawn")` | :45 (`hold`) | up to 87 | **class write → content-visibility: visible** |
| `getBoundingClientRect()` (bottom / next top) | :81 | up to 87 ×2 | per-part geometry read **after class write** |
| `scrollBy(0, d)` | :81 | up to 87 | scroll write |
| `classList.remove("cw-drawn")` | :48 (`hold`, 2×RAF later) | up to 87 | class write (deferred 2 frames) |

There is **no batching** of the geometry reads and the class writes: the code
interleaves one `hold()` (write) with two `getBoundingClientRect()` (reads) per
part, inside a single synchronous `step()` loop.

### A4. How many times each runs in the recorded initial-load interval

- v0: `measure()` ran at least once from the `load`/`later()` path (the 271.7 ms
  flush). `hold()` added `cw-drawn` to the parts `todo` selected (the parts
  above the screen at initial width). The `step()` loop then reads geometry per
  part.
- The **initial** `measure()` runs **before any user scroll** (wall.js:91:
  `if (document.readyState === "complete") later(); else addEventListener("load", later);`).
  On first load at width 0→`width` (set by the ResizeObserver), every part has
  `p.w !== width` (initialized `p.w = 0`, :63), so the filter at :67 considers
  **all 87 parts** and reads `getBoundingClientRect().bottom` on each — the
  whole-wall read whose flush Gecko reports as the 271–354 ms `Styles` event.

---

## B. Separate JavaScript-independent layout path

**Important.** The reporter established that disabling JavaScript does **not**
eliminate the initial freeze. `wall.js` is therefore **not** the only
necessary explanation. The JS-independent cost lives in the server-rendered
wall markup and its CSS.

### B1. How the wall is generated and injected

- `site/credits.mjs` `renderWall(data, lang)` (lines 631–686) builds the wall
  **entirely on the server** into `#wall`:

  - `const PART = 40;` (line 541) — rows are chunked into parts of 40.
  - Each part is `<div class="cw-part" style="--h:${h}px"><table class="cw">…`
    (line 682). `--h` is a **guessed height** (lines 676–680):
    `h += 24 + Math.max(58, Math.min(n, SHOWN) * 46 + (n > SHOWN ? 22 : 0))`
    where `SHOWN = 3`, `n = count(p)` (the person's number of changes).
  - **Every contributor row and every nested `<details>` is present in the
    initial HTML** — `renderWall` emits all rows (line 666) including the
    `<details><summary>…</summary><ul>…</ul></details>` for each person with
    more than `SHOWN` items (line 665). Nothing is lazy-loaded by JS.
  - The rendered wall is then **server-injected** by `site/worker.js`
    `withWall` (lines 490–500): an `HTMLRewriter` replaces `#wall`'s content
    with `env.ASSETS.fetch("/contributors/{lang}.html")` (the pre-rendered
    HTML produced at deploy by `credits-cli.mjs`).

- Measured on the page (r1, JavaScript on — the report §2):
  **3,476 rows, 87 `.cw-part` wrappers, 87 `.cw` tables, 628 nested `<details>`,
  2,324 `<img>`, 81,621 `#wall *` descendants, `content-visibility: auto`,
  `contain-intrinsic-size: auto 7360px`.**

  I verified the `--h` estimate reproduces exactly from the rendered DOM
  (0 mismatches across all 87 parts) and the sum of `--h` is 397,334 px vs the
  measured `#wall` height 396,968 px (within 0.1%).

### B2. The CSS controlling initial rendering of the chunks

`site/public/docs.css` @ `e752778c`:

```css
/* docs.css:185-187 */
.cw-part { content-visibility: auto; contain-intrinsic-size: auto var(--h, 4000px); }
@media (max-width: 600px) { .cw-part { contain-intrinsic-size: auto calc(var(--h, 4000px) * 1.9); } }
.cw-part.cw-drawn { content-visibility: visible; }
```

- `content-visibility: auto` on each part means the browser **skips layout and
  paint for off-screen parts**, using the `contain-intrinsic-size` guess
  (`--h`) instead. This is what limits the *steady-state* cost — it is also
  what the comments in credits.mjs:668–673 and wall.js:32–36 describe.
- The responsive rule (`max-width: 600px`, line 186) multiplies the guess by
  1.9 on phones. At the recorded 1280 px viewport **this rule does not apply**;
  the effective guess is `--h` exactly.
- `.cw-part.cw-drawn { content-visibility: visible; }` (line 187) is the rule
  `hold()`'s class toggle flips between `auto` and `visible` — this is the CSS
  state that the `:78` class write changes and the `:81` geometry reads must
  flush.

### B3. What the profiler shows for the JS-independent layout

The Firefox report (§4b) attributes the dominant freeze work to
`Layout / Reflow` (frame construction + table/block layout, 50.5% aggregate)
and `Style / Restyle` (30.9%), with the largest initial
`RefreshDriverTick`/`DoFlushPendingNotifications InterruptibleLayout → Reflow`
of **1,297 ms** (r1). These are the **initial layout of the 87 server-rendered
tables / 3,476 rows** — i.e. the same DOM that exists with JavaScript disabled.
The report's §5 notes the Layout↔Style split is run-to-run unstable but
**Layout+Style together are stable at 70–87%** of the freeze's active
main-thread samples.

**No JavaScript-disabled profiler recording exists.** I confirmed:
- The Firefox capture harness (`run_capture.py`) never disabled JavaScript
  (`--disable-javascript` is absent; the report §1 states "No JavaScript was
  disabled; no script was blocked").
- There is no `noscript`/JS-disabled profile artifact in the diagnostic
  directory (`profile-runv0/r1/r2.json` only; the JS-disabled freeze is only
  the reporter's **historical observation** — 3,476 rows / 81,621 descendants —
  recorded in the report §2, not a profiled run in these artifacts).

So: the JavaScript-disabled freeze is an **observed fact** but has **no
profiler recording here**; its attribution to the server-rendered
`content-visibility: auto` chunk layout is the report's stage attribution
extended to the JS-independent DOM, not a measured JS-disabled trace.

---

## C. Existing Edge contrast (control, not a correctness proof)

From `artifacts/edge-wall-diagnostic/report.md` and the raw `analysis-run*.json`
(Edge 159.0.4402.55, same page, `wall.js`/`docs.css` byte-identical — the Edge
report confirms both fixtures are byte-identical to the Firefox-run ones):

| | Firefox 162 | Edge 159 |
|---|---|---|
| `measure()`-attributed forced work | one whole-wall `Styles` flush, 272–354 ms | 87 × `Document::UpdateStyleAndLayout`, **0.24–0.50 ms total per call** (max single 9–27 µs) |
| `Layout`/`UpdateLayoutTree` inside `measure()` | (flush covers the wall) | **0 events** — style-only, incremental |
| Initial wall layout | largest single Reflow 1,297 ms | 87 incremental per-part Layouts, largest single 31–37 ms (one outlier run 313 ms) |
| Layout total | 50.5% of active samples | 443–766 ms |
| Style total | 30.9% of active samples | 175–333 ms |

The Edge trace confirms the **same source sequence** (`measure` FunctionCall
from `https://usemagpie.ai/wall.js`) produces **87 tiny incremental per-part
flushes**, whereas Firefox produces **one whole-wall flush**. Edge's
`measure()` work is ~0.2% of its own initial-layout cost; Firefox's
`measure()`-driven flush (v0: 271.7 ms) is comparable in magnitude to the
initial layout itself.

**Do not read Edge's performance as proof the source is universally correct.**
The point is the *distinction*: Firefox places a whole-wall synchronous style
flush on its rendering path, Edge decomposes the same work into 87 incremental
per-part operations.

---

## D. Candidate corrections (smallest plausible first)

Ranked by size and by how directly each targets a confirmed cost. For each:
source lines to change, current work, work eliminated, whether it helps
JS-enabled, JS-disabled, or both, and the regressions to watch.

### D1. Defer the initial `measure()` until a part is actually needed
**(smallest, JS-enabled only)**

- **Lines**: `wall.js:91` (`if (document.readyState === "complete") later(); else addEventListener("load", later);`).
- **Current work**: on load, `later()` → `setTimeout(measure, 250)` runs
  `measure()` unconditionally. Because every part has `p.w = 0 ≠ width` at
  first width, the :67 filter reads `getBoundingClientRect().bottom` on **all
  87 parts** — the whole-wall read that forces the v0 271.7 ms flush.
- **Eliminated**: the **initial** whole-wall geometry read and its forced
  whole-wall style flush — but only until a scroll/resize/finder action makes
  a part genuinely need drawing. This is the single largest
  `measure()`-attributable cost.
- **JS-enabled only.** Does **not** touch the JS-disabled layout path.
- **Regressions to watch**: the `later()`/`measure()` path is also what draws
  a part a **jump** went past (a link to a row id, the finder, the scroll
  bar) — wall.js:51–57 comment. If `measure()` never runs until a scroll, a
  jump that lands past an undrawn part still needs `measure()` on the
  `hashchange`/`land()` path (wall.js:135–154 already calls `hold()` +
  `scrollIntoView()` for that). Must not defer past the point where the
  anchor lands.
- **Evidence needed**: a JS-disabled + JS-enabled A/B re-run; confirm the
  v0-style whole-wall flush disappears from the profile while anchor/finder
  navigation still works.

### D2. Only measure parts the IntersectionObserver says are on screen
**(small, JS-enabled only)**

- **Lines**: `wall.js:63` (`io.observe(p.el)`), `wall.js:60-62` (IO sets
  `p.on`), `wall.js:67` (filter).
- **Current work**: the :67 filter scans all 87 parts and calls
  `getBoundingClientRect()` on each, regardless of on-screen state.
- **Eliminated**: the `getBoundingClientRect()` call for parts that are
  **off-screen and not needed** — the IO already knows `p.on` and `p.w`.
  Note: the filter's purpose is to find parts *above* the screen (drawn once,
  nearest first, for scroll-back anchoring) — those have `bottom <= y0`, which
  is precisely the off-screen-above case, so an IO-based selector must still
  catch them. This is not a pure on-screen filter.
- **JS-enabled only.**
- **Regressions**: a part that is *above* the viewport is not "intersecting",
  so keying the filter off `p.on` alone would skip exactly the parts the code
  is designed to pre-draw (wall.js:51–57). The selection criterion must remain
  "not yet drawn at this width AND above the top", which needs the geometry
  read; only the *whole-wall* scan can be narrowed.
- **Evidence needed**: confirm the pre-draw-above behavior is preserved
  (scroll up after a jump still anchors).

### D3. Batch the geometry reads before the class writes
**(small–medium, JS-enabled only)**

- **Lines**: `wall.js:71-82` (`step()` loop).
- **Current work**: interleaves `hold()` (write) with two `getBoundingClientRect()`
  (read) per part, so each part forces its own style/layout flush (Edge sees
  87 flushes).
- **Eliminated**: the read-after-write flush per part — reads would be done
  for all `todo` parts *first* (one flush), then the class writes applied
  (no intervening geometry read), then the compensation `scrollBy` computed
  from the pre-batched geometry. This matches Edge's "87 tiny flushes" down
  to "1 flush per measure()" — but note Edge already handles the per-part
  flushes cheaply; the Firefox saving is the difference between one whole-wall
  flush and N per-part flushes.
- **JS-enabled only.**
- **Regressions**: `hold()`'s 2-frame `classList.remove` (wall.js:47–49) and
  the scroll-compensation `d` (wall.js:81) depend on reading geometry *after*
  the class change. Batching changes the exact value of `d` (the
  compensation is computed against the pre-change geometry, not the
  post-change geometry) — the whole point of the `if (next && bottom <= y)`
  guard. Must be validated against scroll-anchoring behavior.
- **Evidence needed**: A/B profile; verify the per-part flush count drops and
  the compensation still keeps the viewport in place.

### D4. Cache/reuse geometry across `measure()` calls
**(medium, JS-enabled only)**

- **Lines**: `wall.js:58` (`width`/`soon`/`busy` state) — add a per-part
  cached `bottom`/`top` that is invalidated only when the part is drawn or the
  width changes.
- **Current work**: re-reads the same part geometry on every `measure()` call
  (the filter :67 re-reads all 87 every time).
- **Eliminated**: repeated whole-wall reads across multiple `measure()` calls
  within the same width.
- **JS-enabled only.**
- **Regressions**: stale geometry after a width change, after a search `run()`
  hides rows, after a part is drawn. Must be invalidated on resize
  (`ResizeObserver` already sets `width`) and on `run()` (which toggles
  `hidden`/`cw-drawn`).
- **Evidence needed**: correctness of cache invalidation on every mutation
  that changes part geometry.

### D5. Reduce the number of parts / rows each with a large `--h` guess
**(affects BOTH JS-enabled and JS-disabled — this is the JS-independent path)**

- **Lines**: `credits.mjs:675-682` (part chunking + `--h` guess), `docs.css:185-186`.
- **Current work**: 87 parts × 40 rows each, each with a guessed `--h`
  (2,952–7,360 px). The initial layout lays out 87 tables × 40 rows (3,476
  rows total). With `content-visibility: auto` the browser still must construct
  frames and (on first layout) style/layout the parts near the screen — the
  report's Layout/Reflow 50.5% is exactly this. The `--h` guess is an estimate,
  not a measured height; a part whose real height differs from `--h` causes a
  relayout when it is first drawn (the wall.js:51–57 comment documents this).
- **Eliminated**: part of the JS-disabled initial layout cost (fewer/smaller
  parts = less frame construction per flush; better `--h` estimate = fewer
  post-draw relayouts).
- **Both JS-enabled and JS-disabled.**
- **Regressions**: `PART`/`--h` tuning changes layout height, scroll
  anchoring, the responsive phone rule (`*1.9`), and the finder's per-part
  `p.all`/`p.n` cut logic (wall.js:112–117). Any change to part size or count
  must re-verify the 628 `<details>` rows and 2,324 images still lay out
  correctly.
- **Evidence needed**: this is the only candidate that touches the
  JS-independent path, so it is the one that can address the
  JavaScript-disabled freeze — but it needs a **JS-disabled profiler
  recording** to validate, which does not exist yet.

### D6. Pagination / virtualization
**Explicitly out of scope for this task** (§6). Not ranked as a "smallest
correction". Only noted because it would eliminate the JS-independent cost
entirely, at the cost of a larger redesign.

---

## E. Remaining uncertainty

1. **No JS-disabled profiler recording.** The JavaScript-disabled freeze is a
   reported observation, not a profiled run here. Any change aimed at the
   JS-disabled path (D5) cannot be validated with existing artifacts.
2. **r1/r2 `measure()` attribution ambiguity.** The r1/r2 large `Styles`
   flushes are driven by the capture harness's own `#wall` geometry probe
   (`.wallrect`), not by `wall.js`. The wall.js→flush link is proven only in
   v0 (271 samples at wall.js:67). A clean re-capture **without** the polling
   probe (or with a probe that doesn't call `getBoundingClientRect`) would
   remove this ambiguity. (This is a capture-harness artifact, not a
   production-code issue.)
3. **Why Gecko differs from Blink** is out of scope (§0) — the report states
   no Gecko-internals investigation was done, and none is claimed here.
4. **Whether `measure()` runs more than once on load.** The profiles show one
   whole-wall flush per `measure()`; the ResizeObserver (wall.js:93–101) can
   trigger additional `later()` calls if `wrap.clientWidth` changes during
   load (it does: 760→1,247 px between 3.7 s and settled state per
   timings-runr1.json). Each such width change re-runs `measure()`.
5. **Exact source line of the r1 `measure()` absence.** In r1/r2 the wall.js
   samples on the stack during the freeze are `wall.js:10:11`, `rowKeys`
   (wall.js:21), `norm` (wall.js:11) — the **search** `run()` path, not
   `measure()`. This is consistent with the freeze window overlapping the
   harness's search-free state, but it means the r1/r2 "wall.js 4.5%" bucket
   in the summary under-counts `measure()` and over-counts `run()`.

---

## F. Recommended next patch

**D1 — defer the initial whole-wall `measure()` until a part actually needs
drawing — is the narrowest change that removes the confirmed largest
`measure()`-attributable cost, and it is safe to try in isolation.**

Rationale:
- The confirmed cost (v0, the only run with clean attribution) is the
  **initial** `measure()`'s whole-wall geometry read at wall.js:67 forcing a
  271.7 ms whole-wall `Styles` flush. D1 removes exactly that initial read
  (and flush) without touching the finder, the anchor/`land()` path, the
  scroll-compensation logic, the CSS, or the server-side HTML.
- D1 is JS-enabled only; it does **not** claim to fix the JavaScript-disabled
  freeze. The JS-disabled path (D5) is a separate, larger correction that
  currently has **no profiler evidence to validate it** — do not implement it
  yet.
- D2–D4 are smaller-than-D5 but larger-than-D1 and carry more regression risk
  (selection criterion, batched-compensation value, cache invalidation); they
  are follow-ups, not the first patch.

**Suggested narrow implementation sketch (for review, not to apply now):**

```js
// wall.js:91 — run measure() on load only if something is already above the
// top (a hash/finder action), else wait for the first scroll/resize.
if (document.readyState === "complete") later(); else addEventListener("load", later);
```
→ guard the initial `later()` so it does not scan all 87 parts when the page
loads at the top with no jump. The `land()` (wall.js:135) and `run()`
(wall.js:103) paths must still trigger `measure()`/`hold()` when they act.

**Validation needed before applying:** a re-capture of the Firefox load with
the harness probe's `getBoundingClientRect` removed (to remove the r1/r2
ambiguity), plus an anchor-navigation test and a finder test to confirm no
regression in pre-drawing parts a jump went past. Do not apply without a clean
v0-style profile showing the whole-wall flush is gone.

---

## Report method note

All profiler numbers in this report come from direct parsing of the raw
`profile-runv0/r1/r2.json` and `analysis-runr*.json` (marker-attached stacks,
sample stacks, marker payloads) via small Python analyzers written for this
task (`scripts/wall_js_stacks.py`, `scripts/marker_stacks.py`,
`scripts/classify_window.py`, `scripts/js_in_window.py`,
`scripts/big_markers.py`). The summarized `report.md`/`stage-analysis.json`
were used only as a cross-check for the stage percentages, not as the source
of the call-chain attribution.

---

# G. 内核机制差异：为什么同样的 wall.js + DOM，Edge 不卡、Firefox 卡

**这是给「内核」问题的回答，不是给「网页修复」的回答。** 网页侧你已用 D6
(`perf/contributors-bounded-dom`，请求时只渲染一页) 解决并实测不卡
(issue #8173 评论 `7648404325`)。以下只讲内核层差异，全部来自已有
Edge/Firefox **原始 trace** 的直接解析，不引入新采集、不编造。

## G1. 决定性对比：强制样式刷新的「单次粒度」

两个浏览器都会在 `wall.js measure()` 读 `getBoundingClientRect()` 时强制
同步刷新样式。差别不在「有没有强制刷新」，而在**一次强制刷新覆盖多少**：

| | Firefox 162 (v0 profile) | Edge 159 (trace-runr1) |
|---|---|---|
| `measure()` 每次调用触发的强制样式刷新 | **1 次**（整墙） | **87 次**（每 `.cw-part` 1 次） |
| 单次强刷覆盖的元素 | **56,149**（遍历）/ 23,590（计算样式） | 单次 2–23 µs，中位 3–4 µs（局部子树） |
| 单次强刷耗时 | **271.7 ms** | 2–23 µs |
| 强刷内部是否触发完整 Layout | 是（整墙 Reflow 跟随） | **否**（0 次 Layout / 0 次 UpdateLayoutTree 在 measure() 跨度内） |

**Firefox 的整墙强刷是「1 次 271.7ms」；Edge 的等价工作是「87 次 2–23µs」。**
这就是"Edge 不卡"的直接内核机制：Edge 把同一次 `measure()` 的强制刷新
**分解成每个 part 一小笔**，Firefox 把它**合并成一次整墙大笔**。

## G2. 这不是"Firefox 只能整墙刷"——平时它也是增量的

Firefox 加载窗口内**所有** `Styles` 标记（`profile-runv0.json`）：

```
t=43096.4 dur=0.1ms trav=22 styled=5
t=43215.8 dur=0.1ms trav=8  styled=4
t=43232.2 dur=0.3ms trav=22 styled=17
t=43254.5 dur=0.2ms trav=13 styled=9
t=43324.5 dur=0.4ms trav=28 styled=28
t=43367.7 dur=0.0ms trav=1  styled=1
t=43505.8 dur=271.7ms trav=56,149 styled=23,590   ← 唯一整墙
t=43783.4 dur=0.2ms trav=7  styled=3
t=43860.5 dur=0.0ms trav=2  styled=1
```

- 除 `t=43505.8` 外，Firefox 的每次样式刷新只有 **1–28 个元素**——Firefox
  平时同样按需增量。
- **唯一**的整墙（56,149 元素 / 271.7ms）在 `t=43505.8`，v0 已证实其栈顶是
  `Element.getBoundingClientRect → measure/todo< (wall.js:67:31)`。
- 所以「Firefox 每次都刷整墙」是**错的**；正确表述是：**`wall.js:67` 的
  `getBoundingClientRect()` 恰好把 Firefox 的一次强制刷新从「增量」打成
  「整墙」**。

## G3. 为什么 :67 在 Firefox 上被打成整墙

`wall.js:67` 读的是 `p.el.getBoundingClientRect().bottom`，`p.el` 是
`.cw-part`。`.cw-part` 带 `content-visibility: auto` + `contain-intrinsic-size:
auto var(--h)` (docs.css:185)。

- **Blink (Edge)** 的 `Document::UpdateStyleAndLayout`（强制）在 `measure()`
  跨度内**没有**任何 `Layout`/`UpdateLayoutTree`，因为 `content-visibility:
  auto` 的 off-screen part **本身没有 dirty layout**——读它的
  `getBoundingClientRect()` 只触发一个极小的、已算好的 `contain-intrinsic-size`
  占位尺寸，无需真正布局子树。Edge 用 87 次 2–23µs 处理，正是「每个
  part 的占位尺寸是独立的小实体」。
- **Gecko (Firefox)** 对 `content-visibility: auto` 的 off-screen part 的
  处理把「content-visibility reveal / resize observer」与「Layout」放在
  **同一个 RefreshDriver tick**（profile 字符串：`Tick reasons:
  HasPendingRenderingSteps(Layout, content-visibility and resize observers, …)`）。
  当 :67 的几何读触发 flush 时，Gecko 把这次 flush 与整墙的
  layout/content-visibility 步进**合并为一次不可中断的
  `DoFlushPendingNotifications`**，覆盖 56,149 元素（87 个 part 的子树）。

结论：**不是 Gecko 缺增量能力，而是 Gecko 把 :67 的强制刷新与
content-visibility 步进合并在同一个 tick 里，导致粒度从「每 part」膨胀成
「整墙」**；Blink 则让每次 `UpdateStyleAndLayout` 只触及单个 part 的占位
尺寸，互不合并。

## G4. Firefox 卡顿的两段（时间分桶，v0）

按 250ms 桶切分 v0 冻结窗口，各阶段样本数：

```
41.0-41.2s  other/parse 混
41.2-42.7s  主要为 html parse insert（nsHtml5TreeOpExecutor::RunFlushLoop，3,476 行逐批插入+刷样式）
42.7-43.2s  主要为 reflow/frame-construction（87 表 × 3,476 行 frame construction + table layout）
43.5-43.7s  主要为 measure() 整墙样式冲刷（244 采样，t=43505.8 的 271.7ms）
43.7-44.2s  script/replay 收尾
```

- **第一段（解析期）**：3,476 行 DOM 逐批插入，每批都同步刷样式（Edge 的
  `ParseHTML` 只有 31 个事件、一次性解析；Firefox 是流式逐批
  `RunFlushLoop`）。这一段**与 JS 无关**——是 JS 禁用时也存在的卡顿主体。
- **第二段（`measure()`）**：v0 的 271.7ms 整墙样式冲刷。这一段是
  JS 启用才有的额外成本，且是**单独**一段（43.5–43.7s），与解析段分开。

所以「JS 禁用的冻结」是**第一段**（解析插入 + 初始布局），
`wall.js measure()` 是**额外叠加**的第二段。两者内核机制不同：
- JS 禁用冻结 = 3,476 行 + 628 `<details>` + 2,324 `<img>` 的流式解析插入与
  87 张表布局（服务端已全部渲染，`credits.mjs renderWall`）。
- `measure()` 额外成本 = 一次把增量打成整墙的强制样式刷新。

## G5. 这对「修内核」意味着什么

你已从网页侧消除**两段都**的素材（D6 把 81,621 后代降到 ≤11,174，初始
HTML 3,476→100 行，最长主线程任务 680ms→无）。若目标是**内核侧**消除
同类卡顿，差异点按可动性排序：

1. **解析期逐批插入的同步冲刷**（G4 第一段）：Firefox 的
   `nsHtml5TreeOpExecutor::RunFlushLoop` 每批插入都强制刷样式。内核可做的
   是让插入批更少/更大（一次插完再统一刷），但这是 Gecko 行为，非本
   网页可控。
2. **content-visibility 步进与强制刷新的合并**（G3）：Gecko 把
   `content-visibility` 的 reveal/步进与 Layout 放在同一 tick。若 Gecko 能
   像 Blink 一样让 `getBoundingClientRect()` 对 off-screen `content-visibility:
   auto` 元素**不触发整墙 flush**（只返回 contain-intrinsic-size 占位），
   `measure()` 就退化为 87 次小笔——这正是 Edge 的行为。
3. **wall.js:67 的整墙几何读**：即使内核不修，把 `measure()` 的 filter 改为
   只读**屏幕上方需要预画的 part**（而非全部 87 个），也能避免把一次强刷
   打成整墙——但这是网页侧（你已用 D6 绕过），不是内核。

## G6. 结论

**Edge 不卡的机制 = Blink 的强制样式刷新粒度是「每个 part 一小笔」
（`content-visibility: auto` 的 off-screen part 无 dirty layout，读
`getBoundingClientRect()` 只算 contain-intrinsic-size 占位，2–23µs/次）；
Firefox 卡的机制 = Gecko 把同一次 `measure()` 的强制刷新与
content-visibility/Layout 步进合并成**一次不可中断的整墙
`DoFlushPendingNotifications`**（56,149 元素 / 271.7ms，v0 唯一整墙样式标记，
栈顶为 `measure/todo<` @ wall.js:67）。这不是「Firefox 不能增量」——Firefox
平时也是 1–28 元素的小增量（G2 表）——而是「`:67` 这一下恰好把增量合并成
整墙」。

---

# H. 内核机制精确化（基于 Gecko/Blink 源码 + v0 profile 复核）

> 本节**修正** §G4/G5 里「解析期逐批插入 + 每批同步刷样式」这一表述。
> 复核 v0 的标记时序后，该表述**不成立**：树插入不是逐批刷样式，而是
> 3 批、每批贴 30ms 预算让出，样式刷在批末**一次性**。精确版本如下。

## H1. v0 的解析与布局真实时序（标记级复核）

| 时刻 (v0) | 事件 | 证据 |
|---|---|---|
| 41.240s | 首棵树操作批 | `HTMLParserTreeOps` (41.240, 1.2ms) |
| 41.24–42.75s | `RunFlushLoop` 循环**等 token**（网络/流式未到，`mOpQueue` 空即 return） | `RunFlushLoop` 采样 1,617 个遍布此段，但无 `HTMLParserTreeOps` 标记 |
| **42.757s** | 树操作批 #1 | `HTMLParserTreeOps` (42757, **30.2ms**) |
| **42.791s** | 树操作批 #2 | `HTMLParserTreeOps` (42791, **30.4ms**) |
| **42.836s** | 树操作批 #3（尾） | `HTMLParserTreeOps` (42836, 7.4ms) |
| 43.000–43.5s | `SetNeedStyleFlush` 峰值（12,970 次） | 脏标记集中在此 |
| 43.086s | **一次**初始布局 | `RefreshDriverTick` 93.7ms + `DoFlushPendingNotifications` 80.6ms |
| 43.506s | `measure()` 整墙样式刷 | `Styles` 271.7ms |

**关键事实**：树操作批只有 3 批（79ms 内完成），每批 `HTMLParserTreeOps`
时长**贴着 30ms 预算**（30.2 / 30.4 / 7.4ms）；`SetNeedStyleFlush` 的 13,634
次里 12,970 次集中在 43.0–43.5s（批末之后）；`RefreshDriverTick` 的
93.7ms 是**一次**初始布局（43.086s），此后衰减到 1–2ms。

**所以 JS 禁用的主体不是「逐批刷样式」，而是「3 批 30ms 的树插入 +
批末一次的初始布局（93.7ms 单次 RefreshDriverTick）」**。这与你上次修复
（D6 把 81,621 后代降到 ≤11,174）的收益来源一致：减少 DOM 总量 → 树插入
批数和布局规模都降。

## H2. Gecko 源码：为什么这样（设计动机）

来源：`parser/html/nsHtml5TreeOpExecutor.cpp`、`dom/base/nsContentSink.cpp`
（gecko-dev master 直读）。

1. **`RunFlushLoop` 注释（line 511–513）："The purpose of the loop here is to
   avoid returning to the main event loop"**。Gecko **有意**让解析器在一次
   事件循环任务里尽量建完整棵树，以减少主线程往返、利用空间局部性。这是
   **设计取舍，不是没做优化**。
2. **批边界 = deadline**：`DidProcessATokenImpl`（nsContentSink.cpp:748）每
   `content.sink.perf_deflect_count`（默认 200）个 token 查一次
   `mCurrentParseEndTime`，超时返回 `NS_ERROR_HTMLPARSER_INTERRUPTED`，
   触发 `ContinueInterruptedParsingAsync`。
3. **预算在 `WillParseImpl` 设一次、不重置**：
   `mCurrentParseEndTime = now + content.sink.perf_parse_time`（默认
   **30,000 µs = 30ms**，`StaticPrefList.yaml:2275`）。v0 的批时长 30.2/30.4ms
   精确贴住这个预算——**机制在工作，每批让出**。
4. **`nsHtml5AutoFlush` 把整批 tree op 包在一个 `BeginDocUpdate`/`EndDocUpdate`
   里**，`EndFlush` 在批末。批末才 `FlushPendingNotifications` →
   `StartLayout`。
5. **`StartLayout` 只在 `mLayoutStarted` 未设时启动一次**
   （nsContentSink.cpp:564–568 `if (mLayoutStarted) return;`）——这是
   "初始布局是一次性的"直接来源（v0 的 93.7ms RefreshDriverTick）。

**取舍本质**：Gecko 用「一次事件循环任务内尽量建树 + 30ms 硬预算让出 +
批末一次性布局」换「少往返、局部性好」。代价是：**一个 30ms 批如果建的
DOM 很大（3,476 行 × 628 details），批末的初始布局就是一次 93.7ms 的
不可中断工作**，且 `mCurrentParseEndTime` 不重置导致长解析后期**不再让出**
（`WillParseImpl` 只在解析开始设一次）。

## H3. Blink 对照：为什么 Edge 不这样

来源：`third_party/blink/renderer/core/html/parser/html_document_parser.cc`
（chromium main 直读）。

- **每次 `PumpTokenizer` 重新计算预算**（`GetTimedBudget(TimesYielded())`，
  line 822），预算**随让出次数衰减**（`kNumYieldsWithDefaultBudget = 2`，
  line 104；`TimesYielded() <= 2` 用默认预算，之后 `kInfiniteTokenizationBudget`，
  line 812–815）——先保证快速 FCP，再放长。
- **`should_yield |= scheduler_->ShouldYieldForHighPriorityWork()`**（line 905）：
  主动为**高优先级/渲染工作让出**。这是 Gecko 没有的：Gecko 只认
  `content.sink.perf_parse_time` 硬预算，**不认"有高优先级渲染任务在等"**。
- **`HTMLParserYieldAndDelayOften`** feature（line 817, 898）可强制更频繁让出。

**结论**：Blink 的解析让出是**主动、每 pump 重算、面向渲染优先级**的；
Gecko 是**被动、解析期一次预算、只认时间**。Gecko 缺的不是"分批"（它每
30ms 也让出），而是**缺 Blink 式"为渲染/高优先级工作主动让出"的机制**。

## H4. 有没有人提过？

**Bugzilla（直接查，不是猜）：**
- **Bug 1521955**（2019-01-22，Olli Pettay 报，**状态 NEW**，最近更新
  2022-10-11）：「**ContentSink should interrupt DOM creation if there is
  pending vsync**」。这正是"H2/H3 指出的缺口"——让解析器在 pending vsync
  时主动让出 DOM 创建，**至今未修**，assigned to smaug。
- **Bug 194540**（2003-02-22，Boris Zbarsky 报，**状态 NEW**）：「Content sink
  interruption fails if load is not in top window」——中断机制在非顶层窗口
  失效。
- 源码引用的老 bug（577508 HTML5 parser regresses 253951、460706 XHR 中断、
  1513292 performance-timeline、1938290 站点慢加载）都是**相关但非本主题**
  （解析中断/布局启动的正确性，非"大规模 DOM 解析卡顿"）。
- Bugzilla 摘要/quicksearch 对「HTML parser jank / parser long task /
  interactive parsing」等关键词**无本主题的开放 bug**。

**本仓库（yetone/magpie）**：issue #8173（contributors wall replay 卡顿）是
本主题；全部 5 条评论都是你（takomitkm）的，**无他人提过"内核解析器
机制"**。搜 "parser content sink DOM creation jank" 无结果。

**本机历史（deja）**：检索「content sink interrupt DOM creation」「HTML
parser chunked insertion」——**无本主题记录**；最接近的是本次 12-12 会话
（你的 D6 设计）。确认**本机从未有人提过/分析过这个内核机制**。

**结论**：这个"Gecko 解析器缺 Blink 式高优先级让出、导致大 DOM 批末一次
初始布局卡顿"的现象，**在 Bugzilla 有同源开放 bug（1521955，7 年未修），
但没有人把「大 DOM 解析 → 批末单次布局 → 用户可感知冻结」这条完整链路
报成 Bugzilla bug**。1521955 是最接近的上游落点。

## H5. 最终回答

1. **不是"Gecko 没做 V8 式优化"**——Gecko 有明确的让出机制（30ms 预算、
   deflect_count=200、`ContinueInterruptedParsingAsync`），且 v0 批时长
   30.2/30.4ms 证明它在工作。
2. **是设计取舍**：`RunFlushLoop` 注释明言"avoid returning to the main
   event loop"，即**有意**少往返、一次建树、批末一次性布局，换局部性。
   代价是**批末单次不可中断的初始布局**（93.7ms）+ **解析后期不再让出**
   （预算只在 `WillParseImpl` 设一次）。
3. **Gecko 缺的是 Blink 式"为渲染/高优先级工作主动让出"**（`ShouldYieldForHighPriorityWork`，
   `HTMLParserYieldAndDelayOften`）。这不是性能退化，是**架构差异**。
4. **有人提过**：Bugzilla **Bug 1521955**（"ContentSink should interrupt DOM
   creation if there is pending vsync"，2019，NEW，未修）是同一个缺口的
   上游表达。若你要在 Mozilla 侧跟进，1521955 是落点；但**没有**现成的
   bug 把"大 DOM 解析→批末单次布局→冻结"整链报出来。

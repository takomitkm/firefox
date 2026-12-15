# Harness changes for the historical fixture (audit)

The `--fixture-dir` integration touched `magpie-contributors/diag_harness.py`.
This audit documents the changes and the **3 real defects found and fixed** while
validating the historical path locally.

## What was added

1. **`--fixture-dir`** on `serve`/`run`/`matrix`/`variants`/`smoke` — overrides the
   fixture directory (default `<repo>/magpie-contributors/fixture`).
2. **`Handler.kind()` / `Handler.fixture_root()`** (classmethods) — classifies the
   fixture as `current` (has `all1.html` + `wall.json` virtualizer) or `historical`
   (no `all1.html`; `default.html` IS the full static table). Discriminator =
   `all1.html` presence.
3. **`validate_run` is kind-aware** — for the historical fixture, `page=default`
   and `page=all1` are both treated as the full-table shape (EXPECT_ROWS all1 band,
   MIN_BODYH/MIN_DESC all1 floors). The virtualizer's live/static 30-row band only
   applies to `kind=current`.
4. **`fixture_kind` recorded** in each run JSON and aggregate CSV column.
5. **`replay.json` location resolution** — historical fixture keeps it at
   `contributors/replay.json` (root has none); current keeps it at root.
6. **`find_browser_root` prefers headless** — see defect 2.

## Defects found and fixed

### Defect 1: historical `replay.json` 404 → page collapsed to 2 rows (not 3150)

**Symptom**: the first historical Edge run showed `rows=2`, `desc=70` — the full
wall never rendered, only the pre-JS static fallback. The replay never started.

**Root cause**: the historical `contributors-replay.js` fetches
`/contributors/replay.json`, but the harness `ALIASES` maps that path to root
`replay.json`. The historical fixture stores `replay.json` under `contributors/`
(root has none), so the fetch 404'd and the replay (which paints the per-person
canvases over the wall) never ran.

**Fix**: kind-aware resolution — for `kind=historical`, `/contributors/replay.json`
serves `contributors/replay.json`.

**Why it matters**: this is exactly the kind of silent-failure a frozen-fixture
harness must not have. A naive "rows in band" check passed the 30-row current
default but the historical fixture needs the replay to mount the real wall. The
`desc>=30000` floor (added earlier for exactly this reason) is what caught it.

### Defect 2: Firefox RSS sampled the user's session (7041 MB / 22 procs)

**Symptom**: every Firefox historical run reported `rss_peak_mb≈7060`,
`peak_procs=22`, `roles={root:4, content/renderer:18}` — implausible for one
headless tab (the probe showed a real headless FF tree is ~885 MB / 10 procs).

**Root cause**: `find_browser_root("firefox")` picked the **most-recently-created
non-contentproc Firefox**. With the user's interactive Firefox session running
concurrently, that was the user's newest tab's process — a 7 GB / 18-renderer tree.
Two compounding issues:
- The filter excluded `--marionette`, but a geckodriver-launched headless FF root
  **carries `--marionette`** (Selenium launches it that way), so the real test FF
  was excluded, leaving only the tiny launcher or nothing → fallback to user FF.
- Nothing preferred `-headless`; an interactive Firefox (no `-headless`) was an
  equally valid "root".

**Fix**: (a) only exclude `-contentproc` / `--type=` (not `--marionette`);
(b) prefer a `-headless`/`--headless` process; (c) among headless candidates, pick
the one with the most descendants (the main process, not the launcher).

**Result**: FF RSS is now 1027–1478 MB / 11 procs across the matrix.

**Why it matters**: this is a **measurement-validity** bug, not just a cosmetic one.
Reporting FF RSS as ~7 GB would have been a false "Firefox is a memory hog" signal,
exactly the kind of contamination this whole diagnostic is designed to avoid. The
frame/timing metrics were unaffected (they come from in-page rAF, not psutil).

### Defect 3: `property` used as class accessor → TypeError / JSON serialization

**Symptom**: the first integration run died with
`TypeError: Object of type property is not JSON serializable`.

**Root cause**: `fixture_root`/`kind` were written as `@property` but referenced as
`Handler.kind` (class, not instance). On the class, a property is the property
object itself; `Handler()` can't be instantiated (BaseHTTPRequestHandler needs
request/server args).

**Fix**: converted both to `@classmethod` and called `Handler.kind()` /
`Handler.fixture_root()` everywhere.

## Backward compatibility

Verified: current fixture with **no** `--fixture-dir` yields `kind=current`,
`rows=30` (virtualized default), `bodyH=7605`, validation OK — identical to the
pre-change harness behavior. Both fixture kinds pass the same `smoke`/`matrix`
paths; the aggregate CSV gained a `fixture_kind` column (new runs only).

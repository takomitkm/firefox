# Phase 3 — Historical fixture fidelity verification

Verifies the reconstructed pre-virtualization fixture is a faithful, self-contained,
locally-servable reproduction of the Dec-12 contributors page.

## HTML/DOM shape vs current fixture

| Property | Historical (Dec-12) | Current default | Current all1 |
|---|---|---|---|
| bytes | 3,145,288 | 51,506 | 3,666,032 |
| `.cw-who` rows (SSR) | 3,150 | 30 | 3,545 |
| `.cw-part` tables | 79 | 0 | 89 |
| `data-wall` (virtualization) | **0** | **1** | 0 |
| `details` | 510 | 30 | 643 |
| `#wall` descendants (rendered) | 72,291 | 790 | 83,327 |

The historical page has **no virtualization** (`data-wall=0`), the full 3150-row
static wall, 79 cw-part tables, 510 details — the pre-refactor shape. The
current-default is virtualized (30 SSR rows, `data-wall=1`, 0 parts).

## Virtualizer absence (source-level)

- Historical `wall.js`: **no `/contributors/wall.json` fetch** (the virtualizer's
  data source). Current `wall.js` fetches it (line 3: "fetches /contributors/wall.json").
- Historical `default.html`: full 3150-row table server-rendered; no `?all=1`
  dependency. Current `default.html` is a 30-row shell that virtualizes.

## Browser load verification (Edge 159 headless, local)

Served the historical fixture standalone and loaded in Edge:

```
ready: complete, title: "Contributors · magpie docs", cwWrap: true
rows: 3150, parts: 79, details: 510, canvases: 2, replayVisible: true
bodyH: 352480, err: null
```

The page **loads and renders correctly**: full 3150-row wall, the replay element is
visible and active (canvases created), no JS errors. `bodyH=352480` matches the
tall static wall.

## Cross-browser rendered shape (harness, both engines)

| browser | rows | parts | details | imgs | bodyH | replay ran |
|---|---|---|---|---|---|---|
| Firefox 162 | 3150 | 79 | 510 | 2013 | 352,561 | yes (net includes replay.json) |
| Edge 159 | 3150 | 79 | 510 | 2013 | 352,480 | yes |

Both engines render the identical full wall (3150 rows, 79 parts) — the harness's
kind-aware validation passes both.

## Provenance

- Source repo: `yetone/magpie`, commit `4aa95364d7de49ac22d77f0ee40be149c19db13a`
  (virtualization refactor parent), page-identical to Dec-12 main HEAD `6f4848f0c5`.
- Method: checkout + `node site/credits-cli.mjs wall` (git-history-derived, no GH
  token, no plugins clone → deterministic).
- Per-file SHA-256 in `fixture-manifest.json`.
- API-derived fields (issue authors, X accounts, Discord joins, commit-address
  logins) **excluded** — not reproducible as-of Dec-12 without a GH token; the
  wall rows/counts (what matters for performance) are deterministic.

## Known fidelity limits

1. **Reconstruction, not confirmed production deployment** — no deployment workflow
   or Wayback snapshot to verify the exact live container commit on Dec 12.
2. **API-derived enrichment absent** — rows present but without issue-author/X/Discord
   fields (documented in `phase1-version-identification.md`).
3. **Row-count difference vs current all1** (3150 vs 3545) is real wall growth over
   3 days, not a fidelity error — flagged as a comparison confound.
4. **Canvas count at load** is 2 (the replay mounts its visible canvas layer
   lazily); the refactor's "2,330+ offscreen avatars" are created progressively as
   the replay runs, not all at page load.

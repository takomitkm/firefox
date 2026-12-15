# Phase 3 — Historical fixture fidelity verification

Verifies the reconstructed pre-virtualization fixture is a faithful, self-contained,
locally-servable reproduction of the Dec-12 contributors page.

## Source (corrected 2026-12-15)

The fixture is built from **`yetone/magpie@6f4848f0c5`** — the **actual Dec-12
main HEAD** (2026-12-12 21:40:42 +0800) — NOT the refactor parent `4aa95364d7`.
`4aa95364d7` is 213 commits later (Dec-14) and is documented separately as a
superseded reference; the page *files* are byte-identical, but the **generated
wall content is not** (the wall grew: 3150 rows at `4aa95364` vs 2688 rows at
`6f4848f0c5`).

## HTML/DOM shape vs current fixture

| Property | Historical (Dec-12, `6f4848f0c5`) | Current default | Current all1 |
|---|---|---|---|
| bytes | 2,540,333 | 51,506 | 3,666,032 |
| `.cw-who` rows (SSR) | 2,688 | 30 | 3,545 |
| `.cw-part` tables | 68 | 0 | 89 |
| `data-wall` (virtualization) | **0** | **1** | 0 |
| `details` | 466 | 30 | 643 |
| `#wall` descendants (rendered) | 60,801 | 790 | 83,327 |

The historical page has **no virtualization** (`data-wall=0`), the full 2688-row
static wall, 68 cw-part tables, 466 details — the pre-refactor shape. The
current-default is virtualized (30 SSR rows, `data-wall=1`, 0 parts).

## Virtualizer absence (source-level)

- Historical `wall.js`: **no `/contributors/wall.json` fetch** (the virtualizer's
  data source). Current `wall.js` fetches it (line 3: "fetches /contributors/wall.json").
- Historical `default.html`: full 2688-row table server-rendered; no `?all=1`
  dependency. Current `default.html` is a 30-row shell that virtualizes.

## Browser load verification (Edge 159 headless, local)

Served the historical fixture standalone and loaded in Edge:

```
ready: complete, title: "Contributors · magpie docs", cwWrap: true
rows: 2688, parts: 68, details: 466, canvases: 2, replayVisible: true
bodyH: 305327, err: null
```

The page **loads and renders correctly**: full 2688-row wall, the replay element is
visible and active (canvases created), no JS errors. `bodyH=305327` matches the
tall static wall.

## Cross-browser rendered shape (harness, both engines)

| browser | rows | parts | details | bodyH | replay ran | validation |
|---|---|---|---|---|---|---|
| Firefox 162 | 2688 | 68 | 466 | 305,411 | yes | OK |
| Edge 159 | 2688 | 68 | 466 | 305,327 | yes | OK |

Both engines render the identical full wall (2688 rows, 68 parts) — the harness's
kind-aware validation (`kind=historical`, band 2500–3000 rows, bodyH ≥ 250k,
#wall descendants ≥ 40k) passes both. The harness records `fixture_kind=historical`,
`fixture.id=fixture-dec12`, and the fixture `source_sha` in every run JSON.

## Provenance

- Source repo: `yetone/magpie`, commit `6f4848f0c50d8f95bea730b09e1410833aa21c2e`
  (the actual Dec-12 main HEAD; page-identical files to `4aa95364d7`, but the
  generated wall is from Dec-12).
- Method: checkout `6f4848f0c5` + `node site/credits-cli.mjs wall` with:
  - GH token **cleared** (`GITHUB_TOKEN`/`GH_TOKEN` unset);
  - the plugins bare clone pinned to the Dec-12 cutoff commit `14333e70`;
  - the npm registry + dist index **filtered** to releases before the Dec-12
    cutoff (via `cutoff-preload.mjs`);
  - `api.github.com` **refused** so API-derived fields (issue authors, X/Discord
    accounts, commit-address logins) stay **excluded**.
- Per-file SHA-256 in `fixture-manifest.json` (and `SHA256SUMS.json` in the
  fixture dir, read by the harness for `fixture_source_sha`).
- API-derived fields confirmed excluded: generated `contributors.json` has
  `issueAuthors=0`, `commitAuthors=0`, `xAccounts=0`.

## Known fidelity limits

1. **Reconstruction, not confirmed production deployment** — no deployment workflow
   or Wayback snapshot to verify the exact live container commit on Dec 12.
2. **API-derived enrichment absent** — rows present but without issue-author/X/Discord
   fields (documented in `phase1-version-identification.md`).
3. **Row-count difference vs current all1** (2688 vs 3545) is real wall growth over
   3 days, not a fidelity error — flagged as a comparison confound.
4. **Canvas count at load** is 2 (the replay mounts its visible canvas layer
   lazily); the refactor's "2,330+ offscreen avatars" are created progressively as
   the replay runs, not all at page load.
5. **Lightweight-tag residual** — `constrain_tags.py` cannot date-filter lightweight
   tags created after the cutoff that point at an ancestor commit (git stores no
   creation date for them); the residual is reported by the script and bounded.

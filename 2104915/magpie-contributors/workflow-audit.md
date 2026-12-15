# Magpie Contributors GHA Workflow Audit

Audit of `.github/workflows/magpie-contributors.yml` as it stands on the
`bug-2104915-artifacts` branch at `2277b740` (2026-12-15).

## Purpose

Run the frozen-fixture diagnostic matrix (page `default`/`all1` × 9 scenarios ×
reps, plus `cw-wrap` variants A/B/C/D3/E1/E2) on GitHub-hosted Windows, for
Firefox 162 (Gecko) and preinstalled Edge (Blink), and upload the run JSONs +
summary CSVs as an artifact.

## What was wrong before this audit

Three real defects caused the first two dispatched runs to fail. Each is
documented with the symptom and the fix.

### Defect 1 — wrong script path (workflow called a non-existent file)

The workflow ran `python "$env:GITHUB_WORKSPACE\diag_harness.py"`, but the harness
lives at `magpie-contributors/diag_harness.py` in the repo tree.

- Symptom (run 49450856092, "Run matrix" step): `can't open file
  'D:\a\firefox\firefox\diag_harness.py': [Errno 2] No such file or directory`,
  then `matrix failed for firefox/static/fresh`, then upload errored
  (`No files were found with the provided path: summary.csv`).
- Fix: all `python "$harness" ...` calls use
  `$harness="$env:GITHUB_WORKSPACE\magpie-contributors\diag_harness.py"`.

### Defect 2 — env-recording step called `.ToString()` on a null

`(& "$env:FF" --version 2>&1).ToString()` returned null when the version probe
produced nothing, and `[ordered]@{}` with a null member failed with
`You cannot call a method on a null-valued expression` (run 49458077767,
"Record versions and environment" step).

- Symptom: `InvalidOperation ... You cannot call a method on a null-valued
  expression` at the `$envinfo = [ordered]@{...}` line.
- Fix: the step is now null-safe — each probe is wrapped in `try/catch`, results
  are `-join ' '` (so `&` output becomes one string), and a `SafeStr` helper
  coerces nulls to `''`. The step is an audit-trail logger and must never fail
  the build.

### Defect 3 — `--static` was inert in the `run` subcommand

`diag_harness.py run` set `Handler.mode` in the runner process, but the fixture
server ran in a **separate** `serve` process, so `--static` never reached the
server. This made `run --static` silently serve the live (virtualized) page
instead of the static 30-row table.

- Fix: `run`/`matrix`/`variants`/`smoke` each start **their own** fixture server
  on `--port`, so `--static`/`--block-external` take effect in-process. `serve`
  remains only for manual inspection.

## Current design

- `runs-on: windows-2025` (was `windows-latest`).
- **One** `diagnostic` job; browsers run **sequentially** (Firefox 162 installed
  via MSI into `$RUNNER_TEMP`, Edge preinstalled). Sequential avoids two browser
  driver/server instances competing on one runner and keeps per-run attribution
  clean.
- Phases, each a separate step (so a failure is attributable to one phase):
  1. `Run matrix default/live` — default page, live fixture, 9 scenarios × 5 reps
     × (FF + Edge), port 8801.
  2. `Run matrix all1/live` — all1 page, live fixture, 9 × 5 × 2, port 8802.
  3. `Run matrix default/static` — default page, static fixture (wall.json 404),
     9 × 5 × 2, port 8803.
  4. `Run variants default/live` — A/B/C/D3/E1/E2 on default/live, 6 variants ×
     3 reps × 2, port 8804.
  5. `Aggregate all phases` — 4 `aggregate` calls to `summary-*.csv`.
- `env.json` records runner OS/arch/name + python + selenium + Firefox/Edge
  versions and paths (the audit trail).
- Artifact `magpie-diagnostic-results` uploads `env.json`, `summary-*.csv`, and
  all `out-*`/`outv-*` run JSONs. Raw profiles stay on the runner (run JSONs
  record filename + SHA-256 only).

## Hardcoded matrix rationale

The matrix is **hardcoded** (not `strategy.matrix` with `workflow_dispatch`
inputs) because fork `workflow_dispatch` drops `inputs` — parametrizing via
inputs proved unreliable. To vary a cell, edit this file.

## Acceptance verified

- `scripts/precheck_workflows.py .github/workflows/magpie-contributors.yml` →
  `RESULT: PASS` (9 run blocks, YAML-parse + per-run-block shell parse; one
  benign `Start-Process` warning on the msiexec step, which is intentional and
  followed by a `Test-Path` verify + `throw`).
- Local dry-run of the exact pwsh steps on this machine: FF 162 + Edge 159 both
  launch; the harness runs all phases; see `smoke-report.md`.

## Remaining risk

- Firefox MSI install location varies; the discovery now checks the target dir
  AND both default Program Files locations and throws if none found.
- The `windows-2025` image may have a different Edge/Chrome/chromedriver set
  than local; `env.json` + `browser_meta` in each run JSON captures what ran.

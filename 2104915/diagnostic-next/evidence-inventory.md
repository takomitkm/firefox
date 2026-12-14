# Evidence inventory & supersession map (Bug 2104915)

Scope: `2104915/` fork branch (22 session dirs, 528 files, ~38 MB, text-only) plus
local raw captures at `S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/etl/`
(7 ETLs, 10 profiler JSONs, decoded XML, scripts). No original was modified.

## Session directories (from INDEX.md / READMEs)
| dir | purpose (one line) |
|---|---|
| 00-bug2104915-layout-rootcause-and-filing | initial content-visibility layout diagnosis + Bugzilla filing drafts (RETRACTED) |
| 01-cv-wall-layout-rootcause | controlled content-visibility A/B (87/88 placeholder; Reflow 377→7.8ms) |
| 02-symbolication-bench-matrix | symbolication benchmark matrix |
| 03-font-ipc-decision-and-crossbug | font IPC decision cross-referencing Bug 2052450 |
| 04-investigation-a-final-verdict | investigation A verdict |
| 05-parent-side-922ms-attribution | parent-side attribution of r1 922ms (superseded — parent in top-level threads) |
| 06-harness-contamination-ab | BiDi harness contamination A/B |
| 07-path-b-cold-font-rootcause | GHA cold CSS-family path B rootcause (294ms/6 tx) |
| 08-path-b-dispatch-review | path B dispatch review |
| 09-loadcmaps-head-of-line | LoadCmapsRunnable head-of-line blocking (session-09 profiler) |
| 10-loadcmaps-diagnostic-patch | v1 diagnostic patch + modified FF162 sources |
| 11-stock-release-etw-capture | stock FF162 ETW capture + patch-audit/mod-tree + v2 patch |
| 12-etw-evidence-closure | ETW evidence closure (HardFault/FileObject, IPCMessages) + v3 patch |
| 13-evidence-reconcile-expdesign | evidence reconciliation + experiment design; BiDi gates split |
| 14-source-rootcause | source-level LoadCmapsRunnable rootcause at pinned 935724ec422; 12 gecko sources |
| 15-source-revision-corrections | source citation/path fixes (family identity NOT VERIFIED, HOL=run-to-completion) |
| 16-gha-build-readiness | v2 patch audit + Windows GHA build workflow (never dispatched here) |
| 17-cswitch-decoder-audit | CSwitch opcode-36 = Thread class PRESENT; "0 CSwitch" retracted |
| 18-cswitch-schema-provenance | CSwitch class GUID terminology, official WaitReason, per-TX counts = pilot5 ONLY |
| 19-gha-cold-matched-etw | B1 matched warm capture attempt (cold axis NOT RUN) |
| 20-clock-bridge-correction | old first-ETW anchor invalidated; Unix-wall-clock bridge NOT VERIFIED |
| 21-qpc-native-clock | QPC-native bridge VERIFIED for ≥3ms warm; 2–7ms residual = wall-clock-only |
| diagnostic-next | THIS round: audit + official ETL header + BLOCKED build/capture |

## Supersession map (claims → later correction)
| claim | first seen | withdrawn/corrected by | current status |
|---|---|---|---|
| Gecko ignores content-visibility:auto during initial layout | 00, Bugzilla Comment 1 | Comment 3 + 7; 01 controlled A/B | WITHDRAWN |
| `<table>` direct content-visibility is bug | 00 | Comment 2 | RESOLVED as expected spec behavior; not root cause |
| original 929ms attributed to AddFamilyToFontList | 03/04 | Comment 5 | WITHDRAWN — r1 is cmap fallback (`SearchAllFontsForChar`→`InitializeFamily(...,true)`) |
| parent process not sampled during r1 interval | 04/05 | Comment 6 | WITHDRAWN — parent GeckoMain in top-level `threads`, 924 samples |
| parent spent 922.91ms on font init | 05 | Comment 6 + 7 | WITHDRAWN — no parent font stack sampled; CPU delta ~6.83ms |
| repro.html reproduces 929ms font IPC | 00 | Comment 5 | WITHDRAWN — 2.0/4.3/0.3ms, CPU-bound layout fixture only |
| CSwitch = 0 in traces | early ETW phases | 17 | WITHDRAWN — 1,758,449 Thread-class opcode-36 events present |
| byte-13 WaitMode decoded | 17 | 18 | NOT VERIFIED — out-of-range; offsets not moved |
| pilot5 per-TX CSwitch attributed to GHA cold | 17 | 18 | WITHDRAWN — different capture provenance |
| first-ETW-event anchor / Unix wall-clock bridge | 19 | 20 | INVALID (tracerpt +07:59, arbitrary anchor) |
| ETW↔profiler correlation NOT VERIFIED (all windows) | 20 | 21 | SUPERSEDED for ≥3ms: QPC-native bridge VERIFIED (holdout p99 0.0064ms) |

## Key artifact hashes (historical, unchanged)
| artifact | sha256 | source |
|---|---|---|
| wall.js | 6f6f2ecce564932c040f37f0a6db33ec802ddb8295f56d5ac08ca029a6468349 | session 00 draft |
| docs.css | 889ffac620c73b30c48c8e05c5c92419fecd0117af567ac79ca098258a1a6cea | session 00 draft |
| live-page snapshot (2026-12-13) | 32c0f04ed90c9e289c6a228522f4dd128d3dfd9143dd3b09fd597cfd83e1134c | session 00 draft |
| repro.html | 3d6e7d387bb4dee32a703e9a50e976a99a8171b6e48b497edc33382f07fbc11f | session 00 draft |

## Browser build / revision
- Historical live capture: stock Firefox 162.0, xul.dll breakpadId `1E17D5D760F3980C4C4C44205044422E1`.
- Source pin: git `935724ec422abe78319df96b43da22a28b2f6b7d` / hg `37cde210054934bf909a7b6bb83a4c3e51441d0f`.
- v2 diagnostic patch sha256 `fa8640ee8062e537e1917b9f56c631fc199ceecdac5dd2c6423c76293bea5517`.
- v3 patch (`fontinit-diagnostic.v3.patch`, session 12) never compiled; memory records an `aStartIndex` compile error.

## Evidence confidence rules carried forward
- profiler sample count ≠ function-call count ≠ IPC transaction count (923 samples = 1 transaction in r1; 292 samples = 6 transactions in GHA).
- 922.91ms = wall-clock IPC wait in **content**; parent-side font work measured ~0 samples, ~6.83ms CPU delta.
- B1/B2/B3 no-BiDi runs (12.7/13.3/25.2ms IPC) used warm OS cache → interference suspicious but not quantified.
- OS-level cache cold vs Firefox-process cold vs profile cold must be stated separately; no host reboot/cache manipulation done in any phase.

## Detailed supersession references (file:line, ROOT = .../2104915/)
- content-visibility root cause withdrawn: `2026-12-13T2150_02/CORRECTED-FINDINGS.md:3,37,43-49`,
  `FINAL-DELIVERABLE.md:8-11`, `2026-12-14T1830_13/reports/LOADCMAPS-EVIDENCE-...md:54,158,364-366`,
  `14/reports/LOADCMAPS-RUNNABLE-SOURCE-ROOTCAUSE.md:377`, `15/...-AMENDED.md:377`.
- first-ETW-anchor invalid: `19/report:83,86`; `20/reports/LOADCMAPS-CLOCK-CALIBRATION-
  CORRECTION.md:7,32,38-42`; `20/B1 report:6-9,105,118-119`.
- 2–7ms bridge NOT VERIFIED: `20/...CALIBRATION...:9,42`, `20/B1 report:20,111,142,191`;
  superseded for QPC join by `21/reports/LOADCMAPS-QPC-NATIVE-...md:57,111`.
- sample-count=IPC-count withdrawn: `04/FINAL-VERDICT.md:32,37-40,91,411`,
  `03/CROSS-BUG-RECONCILIATION.md:90`, `13/...DESIGN.md:224,364-366`, `06/report:17,72`, `07/report:90`.
- CSwitch=0 withdrawn: `17/report:109,277,288`; `18/report:98,179`; provenance retracted `18/README.md:18,26`.
- parent-JS identity wrong: `08/analysis/parent-js-identity.md:3`, `08/report:7`;
  zero font samples wrong: `09/report:155`; aLoadCmaps/TX3 wrong: `15/report LOADCMAPS-SOURCE-
  REVISION-CORRECTIONS.md:42,67,84,148`.

## Diagnostic patch versions (exact sha256)
| version | sha256 | bytes/hunks | files | notes |
|---|---|---|---|---|
| v1/mod | 397c937620e44f1c8478fa0de0c645c43aa179e309946d9b36ec0ab49345e1c3 | 44,286 / 42 hunks | `10/patch/fontinit-diagnostic.patch`, `11/patch-audit/fontinit-diagnostic.patch` | initial instrumentation |
| v2 | fa8640ee8062e537e1917b9f56c631fc199ceecdac5dd2c6423c76293bea5517 | 49,498 / 40 hunks | `11/patch-audit/fontinit-diagnostic.v2.patch`, `16/patch/fontinit-diagnostic.v2.patch` | compile bug recorded at `12/report:221-224` |
| v3 | 1055ae9f6ccec938bfc19808e8cd6d9600eeedac996f9559d8f891ef97c7d6a6 | 50,053 | `12/patch/fontinit-diagnostic.v3.patch` + `DIAGNOSTIC-PATCH-METADATA.v3.json:18-19` | fixes 7.1–7.4, never compiled |

Diagnostic branch `diagnostic/fontinit-loadcmaps` commit chain:
`b2c390ddd10b02af8585a65653ef96b0a7cf4fba` → `8d67f8fea2c948a4a126c1e9a1c43197aaa9d187` →
`0241e808a0805ba69659254d9fcd98b7249cb0a6` → `561db9a27497e68f7f1cbb22487a0ed37d9f42d2` (tip;
`16/report:446`, `16/evidence/push-ledger-branch.json:6-7`). `16/README.md:3` "tip 0241e808" is stale.

## GHA / capture IDs
- GHA run `49125630223` (magpie `ci/bug-2104915-cold-font`): profiles/metrics/symbolized JSON
  (`03/DECISION:40-46`). Check-run failures `49190678819`, `49191356555` (no jobs; `16/report:448`).
- ETL hashes: pilot5 `38b9b8ab…` (`11/report:54`), negctl `7d50488a…` (`11/report:55`),
  b1-preflight2 `b5dadd47…` (`19/etl/etl-info-b1-preflight2.txt:1-7`, 10/10 gates),
  b1-warm-r1/r2/r3 `ec8521ee…`/`f3c74b5c…`/`5fd2cea7…` (`19/report:60-62`).
  Full hashes in the corresponding `etl-info-*.txt` files. Cold-cache axis NOT RUN.

## Original artifact locations outside the fork tree (read-only; do not overwrite)
- r1 live profile: `S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/profile-runr1.json` (`05/report:61`).
- GHA profiles: `.../bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_{1,2,3}.json`
  and `font-cold-repro/*` (`07/report:160`, `07/analysis/CAPTURE-METHOD-AUDIT.md:12,20`).
- evidence-snapshot + variants: `.../artifacts/firefox-wall-diagnostic/evidence-snapshot`,
  `.../variants/cisfixed`, `.../cvvisible`, `.../bugzilla-drafts/repro.html`, `.../environment.json`.
- Workspaces: `.tmp/fontipc-{parent-investigation,harness-control,path-b-investigation,investigation-a,
  loadcmaps-diagnostic,loadcmaps-investigation,path-b-dispatch-investigation,2104915-etw}`.
- Raw ETLs: `C:/Windows/Temp/ffipc/ffipc-pilot5.etl`, `ffipc-negctl.etl`,
  `C:/Windows/Temp/ffipcb1/ffipc-b1-*.etl`; copies also under `.tmp/fontipc-2104915-etw/etl/`.

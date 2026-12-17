# Bug 2104915 investigation artifacts

Text/class outputs (reports, analysis JSON/logs, scripts, diff/patch),
one folder per result-producing session, ordered by time.
Raw evidence profiles (large .json) intentionally excluded.

- `2026-12-12T1941_00-bug2104915-layout-rootcause-and-filing/` — Original Bug 2104915 filing: contributors-wall freeze root cause + Bugzilla draft (18 files, 355 KB)
- `2026-12-13T1033_01-cv-wall-layout-rootcause/` — content-visibility wall layout root cause (bench/probe session) (46 files, 102 KB)
- `2026-12-13T2150_02-symbolication-bench-matrix/` — Profile symbolication + font-IPC benchmark matrix (12 files, 384 KB)
- `2026-12-14T0038_03-font-ipc-decision-and-crossbug/` — Font-IPC phase decision + cross-bug reconciliation (GHA path B setup) (25 files, 202 KB)
- `2026-12-14T0130_04-investigation-a-final-verdict/` — fontipc-investigation-a: r1 922ms font-IPC verdict + source verification (21 files, 1361 KB)
- `2026-12-14T0158_05-parent-side-922ms-attribution/` — fontipc-parent-investigation: parent-side 922ms attribution (11 files, 29 KB)
- `2026-12-14T0230_06-harness-contamination-ab/` — fontipc-harness-control: BiDi/no-BiDi A/B contamination experiment (12 files, 30 KB)
- `2026-12-14T0415_07-path-b-cold-font-rootcause/` — fontipc-path-b-investigation: GHA cold-font 294ms root cause (33 files, 1976 KB)
- `2026-12-14T0521_08-path-b-dispatch-review/` — fontipc-path-b-dispatch-investigation: parent JS identity + IPC dispatch correction (34 files, 348 KB)
- `2026-12-14T0612_09-loadcmaps-head-of-line/` — fontipc-loadcmaps-investigation: LoadCmapsRunnable head-of-line blocking (40 files, 22247 KB)
- `2026-12-14T0735_10-loadcmaps-diagnostic-patch/` — fontipc-loadcmaps-diagnostic: diagnostic instrumentation patch (22 files, 856 KB)
- `2026-12-14T1058_11-stock-release-etw-capture/` — fontipc-2104915-etw: stock FF162 ETW capture + patch audit v2 (83 files, 6611 KB)
- `2026-12-14T1430_12-etw-evidence-closure/` — fontipc-2104915-etw: ETW evidence closure — negctl validity corrected, FileObject->FileRundown mapping PROVEN, CSwitch=0, clock calibration, v3 patch + metadata (26 files, 345 KB)
- `2026-12-14T1830_13-evidence-reconcile-expdesign/` — Bugzilla Comment #5 reconciliation + cold/warm x BiDi experiment design + revised gates (9 evidence gates) + verbatim bug comments (5 files, 89 KB)
- `2026-12-14T1940_14-source-rootcause/` — source-level LoadCmapsRunnable root cause at pinned 935724ec422 (call graph, TX3/TX4 vs TX6, evidence matrix, v3 coverage, runbooks A/B) + pinned gecko sources (13 files, 944 KB)
- `2026-12-14T2010_15-source-revision-corrections/` — source-revision corrections (family identity NOT VERIFIED, TX3 path fix, aLoadCmaps guard fix, HOL=run-to-completion) + amended source report + verified gfxTextRun anchors (5 files, 209 KB)
- `2026-12-14T2100_16-gha-build-readiness/` — diagnostic patch audit (v2 fa8640ee), hg 37cde210→git 935724ec mapping, dispatch-only Windows GHA build workflow + CI scripts, C++ COMPILE NOT RUN (build must run on school machine) (13 files + README/FILELIST, ~137 KB)
- `2026-12-14T2210_17-cswitch-decoder-audit/` — CSwitch decoder audit: opcode-36 = Thread provider CSwitch PRESENT (8,810 parent-GM switch-outs), '0 CSwitch' retracted; wait-reason semantics NOT VERIFIED; TX branch matrix + B1 preflight (16 files, 161 KB)
- `2026-12-14T2150_18-cswitch-schema-provenance/` — CSwitch schema+provenance final correction: event-class GUID terminology, official WaitReason names, WaitMode NOT VERIFIED, per-TX CSwitch = pilot5 NOT GHA (provenance retracted) (10 files, 139 KB)
- `2026-12-15T0045_19-gha-cold-matched-etw/` — B1 matched-capture attempt: collector + 10/10 preflight gates + 3 warm local runs (cold-cache axis NOT RUN); max dispatch <=18.7 ms / handler <=10.7 ms does NOT reproduce GHA cold 197/24.7 ms; same-run profiler/ETW clock bridge; 12-section report + fine-grained JSON + scripts (32 text files, ~420 KB)
- `2026-12-15T0225_20-clock-bridge-correction/` — B1 clock-bridge correction: old first-ETW anchor INVALID (tracerpt +07:59 vs UTC+08:00); FF162 marker time = process-start relative; QPC->FILETIME offset 134414992706654241 (0.1ms); 1 anchor only, residual 2-7ms>1ms -> ETW<->profiler correlation NOT VERIFIED; old 26/0/0 withdrawn, corrected 47/55/62 diagnostic-only; array.js 404 PROVEN via GHA log (17 files)
- `2026-12-15T0440_21-qpc-native-clock/` — QPC-native bridge: ReservedFlags=1 QPC, PerfFreq=10MHz; EndTime↔header regression train/holdout p99 0.0064ms/max 0.1888ms; 2-7ms meta residual = wall-clock-only; direct QPC join 47/55/62 (stable ≤2 events at 0.1888ms for ≥3ms windows) => VERIFIED for ≥3ms warm, sub-2ms marginal (10 files)
- `diagnostic-next/` — full diagnostic task: 528-file/22-session audit + Bugzilla Comment 1-7 (incl. new #7: no verified root cause) + official-API ETL header parse (TimeZone Bias -480, QPC scale 1, 0 lost events, selftests PASS); optimized build + cold capture BLOCKED on this host (no MSVC/mach/source tree); final-report with 16-section structure, SHA256SUMS (12 files)
- `phase-22/` — ETW ABI corrected to Windows SDK (no offset hack, selftests PASS); all 7 ETLs reparsed (QPC/10MHz/TZ-480/0 loss) + 38.9M-event CSwitch pairing; HardFault CSV (3 B1, FileIO NOT REPARSED); experiment matrix A1-A5/B1-B3 designed PENDING AUTHORIZATION; root-cause evidence matrix A SUPPORTED / B,C NOT VERIFIED; 37 files
- `2026-12-17T0223_55-ff-bisect-measurement-methodology-audit/` — P0 audit: old FF harness injected rAF observer AFTER driver.get() (post-load), missing the wall freeze; new document-start probe (probe.mjs) separates timeToFirstRaf from inter-frame gaps, maxFrameStall=max(ttfr,gap); pageLoadStrategy=none + pre-get watchdog + force-kill; P1 absent-state/?all=1/pinned-plugins-rev; P2 CPU cadence+thread id. Validation run 49944020099 8/8 green, captured ttfr up to 6.3s (old harness missed it); freeze highly variable, longtask unreliable on FF162 (7 text files)

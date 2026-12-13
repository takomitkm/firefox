# Parent JS identity — GHA `cold_live_1`, corrected clock alignment

This file supersedes the JS attribution in the earlier root-cause report. The earlier "parent was executing PostHog/page JS during tx3/tx4" attribution was wrong because it compared content-process and parent-process sample timestamps directly. Process `meta.startTime` shows the content process (PID 7960) started ~1090 ms after the parent (PID 8580); raw sample times are process-local and not comparable. The exact parent IPC endpoint markers are used below.

## Profile fields inspected

- Parent GeckoMain: top-level `threads[0]`, PID 8580, TID 8312, `processType=default`.
- `frameTable.schema`: `location, relevantForJS, innerWindowID, implementation, line, column, category, subcategory`.
- JS frames are identified by non-null `implementation` (`blinterp`/`baseline`/`ion`); `relevantForJS` and `innerWindowID` corroborate.
- `funcTable` and `resourceTable` are **absent** in this profile; JS function/script identity comes from `frameTable.location` strings.
- `meta.sources.data` is empty.
- Parent `pages`: only `chrome://gfxsanity/content/sanityparent.html`, `chrome://global/content/win.xhtml`, `chrome://extensions/content/dummy.xhtml`. The live page (`http://127.0.0.1:9189/live-contributors-2026-12-13.html`, innerWindowID 10737418241) appears only in content process 6.

## JS identity inside the *content-clock* tx3/tx4 windows (what the earlier report mistakenly compared)

These windows are shown for completeness only; because of the clock offset they are **not** the real parent-side dispatch/handler windows.

| Window (content timestamps applied to parent samples) | Native JS-engine function | JS function | Script URL / resource | innerWindowID | Classification |
|---|---|---|---|---|---|
| tx3 470.078–667.435, 56/194 samples with JS frames | `js::frontend::BytecodeEmitter`, `js::Interpret`, JIT | `normalize`, `suppressWarnings`, `withChoices`, `withPath`, `parseManifest`, `_readDirectory`, `_promiseLocaleMap` | `resource://gre/modules/Schemas.sys.mjs` (152 frame occurrences), `Extension.sys.mjs` (65), `ExtensionParent.sys.mjs` (10), `ExtensionCommon.sys.mjs` (9), `self-hosted` (10) | 0 (chrome/module frames) | **Browser chrome/extension startup JS** |
| tx4 718.478–782.649, 17/62 samples with JS frames | `js::Interpret`, `BytecodeEmitter` | `anonymous`, `asyncEmitManifestEntry`, `_readDirectory`, `runManifest` | `chrome://global/content/customElements.js` (6), `ExtensionCommon.sys.mjs` (4), `Extension.sys.mjs` (4), `XPIDatabase.sys.mjs` (2) | 0; a few innerWindowID 2 (`chrome://gfxsanity/...`) | **Browser chrome/extension startup JS** |

No parent JS frame points to the live page URL or its PostHog script. `ChromeUtils.importESModule` and `ModuleEvaluation` markers in these windows name browser startup modules (`Schemas.sys.mjs`, `Extension.sys.mjs`, `AsyncShutdown.sys.mjs`, `AppConstants.sys.mjs`). So the earlier "PostHog" speculation was unsupported; the actual page JS ran in the content process.

## JS identity inside the *real* parent-side windows (parent-local clock)

See [p2-dispatch-timeline.json](../../analysis/p2-dispatch-timeline.json) and [p2-module-stacks.json](../../analysis/p2-module-stacks.json).

| Parent-side window | Samples | JS with Script URL | Classification |
|---|---:|---|---|
| tx1 dispatch 1245.191–1251.565 | 4 | `TelemetryEnvironment.sys.mjs` `_getPartner`/`_updatePartner`, pref lookup | Browser chrome startup/telemetry JS |
| tx3 dispatch 1560.365–1757.491 | 196 | 0 | **Font/cmap work** (see below), not JS |
| tx4 dispatch 1808.795–1872.823 | 64 | 0 | **Font/cmap work** |
| tx6 handler 1873.571–1898.263 | 24 | 0 | **Font/cmap work** inside the receiver |
| tx2/tx5 windows | 0–1 | none | sub-millisecond, below sampling resolution |

## Answers

- **What exact JS was executing?** In parent clock, only around tx1: Firefox browser-chrome startup modules (Telemetry/p Preferences/Extension schema normalization). The 197 ms and 64 ms waits were not JS at all.
- **Was it browser startup code or page code?** Browser startup/extensions. No page code in the parent.
- **WebExtension or Remote Agent code?** WebExtension startup code (`Schemas.sys.mjs`, `Extension.sys.mjs`, `ExtensionParent.sys.mjs`) ran around the early transaction; no active Remote Agent session (per capture audit).
- **Was the parent processing a task initiated before the content IPC?** The browser chrome/extension startup was already in progress (module imports beginning well before 1245 ms). The font task that blocked tx3/tx4 began at ~1529 parent ms, before tx3's T2 at 1560 ms.
- **Is the JavaScript synchronous on parent GeckoMain?** Yes — JS execute/run markers and samples are on GeckoMain. But it is not what blocked the long IPCs; the blocking task was `LoadCmapsRunnable`.

**Bottom line:** the parent JS workload was browser chrome/extension startup, not the live page's PostHog. The long IPC waits were caused by a separate parent main-thread font task (`LoadCmapsRunnable`), documented in the dispatch timeline.

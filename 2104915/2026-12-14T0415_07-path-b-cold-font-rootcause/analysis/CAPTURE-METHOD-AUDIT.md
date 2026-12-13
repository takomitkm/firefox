# GHA capture-method audit — Firefox Bug 2104915 Path B

Scope: exact method used by GHA run 49125630223 (branch `ci/bug-2104915-cold-font`, commit `d409767be1d6a4f320bdb3c8458da606a350a2fa`) for the cold-font IPC profiles. Read-only audit; no existing evidence or reports were modified.

Sources inspected (all from `takomitkm/magpie` branch `ci/bug-2104915-cold-font`, extracted with `git archive` into `S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/instrumentation/gha-repro-extract/`, never executed):

- `.github/workflows/font-cold.yml` (SHA-256 `8452cb14fac37947cdf9982a4d0105a7c2bdb949f75ad1c57ea01436ca26783c`)
- `scripts/run_cold.py` (SHA-256 `5909ca40fa88c046fd629369a6c8e93389c8b325012bcd6badbaf7fba7be3f28`)
- `scripts/extract_font_metrics.py` (SHA-256 `484cd2148270c1d1f9d0d2e4fbbdaee526e4cb8da8db980cf48095b66e2b4488`)
- `fixtures/repro.html` (SHA-256 `05a19ec1903d570d6c7e2b68cbd529aed83e7bf885ea501e45a42a26e90a7f00`)
- `fixtures/live-contributors-2026-12-13.html` (SHA-256 `c34aadb56d7c56e5bf1b59f63ec1112830b49dbfa167e5defa1e63083d7be20d`)
- GHA metadata under `S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/`:
  - `live-init-chains.json` (`ec449b29961096974e80c7e9b3c428c03f864267c1c916b22ad4d4b6366a17ac`)
  - `live-symbolized.json` (`fd325adba4014c5a7d1c20f56ef987e96cc5a9ab3afc0ed7a19a88f8d4ef192c`)
  - `repro-symbolized.json` (`f3d829ebc884cf2ebf5d353340a641a198f4f25951fe066d0042938634c9198b`)
  - `font-cold-live/metrics-summary.json` (`df54d9c16c18b8f944e72cf90d1ae71019a86944e987c852e96818b3b75f9a03`)
  - `font-cold-repro/metrics-summary.json` (`d9f7c2ea3ee716728c83bd6f7cdd8c109d79400a354ed0aaa204e9fe6fae07ca`)
  - `font-cold-live/run-cold_live_1.json` (`ea988774a66be7e5027a14825b5da2d1ce6f6e2a996959e8c418298c36bbdc98`), `_2.json` (`9dc2cf01c70f076237ba888212c091f6b1551b14df7ccf3b84ee6e41a8048e37`), `_3.json` (`3baa4a45ce13bf2daf8710e7a332c135afe2fceab8b7f83f512f3631000b29eb`)
  - `font-cold-repro/run-cold_repro_1.json` (`66e04b6bb37bac09e959bb08ee553d2e3d344b6ceaccf892fa8783668442c030`), `_2.json` (`bfdb38739a47b516d960def5994d8869e47d5d82e2eef4e65d71b8621405c360`), `_3.json` (`8036af610967ca26d06aff4a108db07aeb3a560fd7bebad5f7cfa3c20e8d4bc8`)
  - profiles: `font-cold-live/profile-cold_live_1.json` (`144ba5110418696dfcba63b614d9f7053725dfce6fba50a10e275b5961daadb3`), `_2.json` (`c50338ea49c91c9c4bb9810be89470143fe7f358caeb6ffc583f778c8fc0a9e2`), `_3.json` (`7e0ee47cedd96de07b0ad4b58a560c35329fecec177b94d79602fba386bb4f24`); `font-cold-repro/profile-cold_repro_1.json` (`d66ddd65f526be565678038c5f79fb30f5e9d5c7b0e984845f6d41853602b4b3`), `_2.json` (`ffad178ba10f9db0d1e637a2b7879ad554aad14fb1dbdaf77c3ff42f942b0926`), `_3.json` (`9cc84251d23c1665b1946b157aa9617e7de1ec9d56a4c2a45f1b6d821e5a6ea8`)
  - `repro.zip` (`2f3b5f8c088594ec4f162ce19df26b760f3dfae756a01b9de2ba760942b52539`; contains only the six `run-*.json`, six `profile-*.json`, and the two `metrics-summary.json` files — no workflow YAML or scripts)
- Existing analysis: `S:/apps/llm/agentwork/.tmp/fontipc-harness-control/analysis/phase5-gha-audit.md` (SHA-256 `2087b00663d212b5aba3e3df6783c777d897100b49d931c63420c1a7de55b618`)

---

## 1. Exact workflow YAML steps relevant to capture

`.github/workflows/font-cold.yml`:

- Line 1: `name: Bug 2104915 - cold font IPC repro (Firefox 162)`
- Lines 3–6: triggers on `push` to `ci/bug-2104915-cold-font` and manual `workflow_dispatch` (input `runs`, default `'3'`).
- Line 19: `runs-on: windows-latest`. Line 23 matrix: `case: [repro, live]`. Line 24: `timeout-minutes: 30`.
- Line 27: `actions/checkout@v4`.
- Lines 29–35 (step "Download Firefox 162 (MSI)", `shell: pwsh`):

  ```pwsh
  $url='https://ftp.mozilla.org/pub/firefox/releases/162.0/win64/en-US/Firefox Setup 162.0.msi'
  Invoke-WebRequest -Uri $url -OutFile "$env:RUNNER_TEMP\Firefox162.msi" -UseBasicParsing
- Lines 37–49 (step "Install Firefox 162", `shell: pwsh`):

  ```pwsh
  $dst="$env:RUNNER_TEMP\Firefox162"
  New-Item -ItemType Directory -Force -Path $dst | Out-Null
  $p=Start-Process -FilePath msiexec.exe -ArgumentList @('/i', "$env:RUNNER_TEMP\Firefox162.msi", '/qn', "TARGETDIR=$dst") -Wait -PassThru
  $ff=(Get-ChildItem $dst -Filter firefox.exe -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1).FullName
  if (-not $ff) { $ff='C:\Program Files\Mozilla Firefox\firefox.exe' }
  if (-not $ff -or -not (Test-Path $ff)) { throw "Firefox install failed: no firefox.exe found" }
  "FF=$ff" | Out-File -FilePath "$env:GITHUB_ENV" -Append -Encoding utf8
  ```
- Lines 51–53: `actions/setup-python@v5`, `python-version: '3.12'`.
- Lines 55–71 (step "Run cold/warm profile captures", `shell: pwsh`):

  ```pwsh
  $fixtures="$env:GITHUB_WORKSPACE\fixtures"
  $outdir="$env:GITHUB_WORKSPACE\artifacts"
  $page = if ('${{ matrix.case }}' -eq 'live') { 'live-contributors-2026-12-13.html' } else { 'repro.html' }
  $n=3
  if ('${{ github.event.inputs.runs }}' -ne '') { $n=[int]'${{ github.event.inputs.runs }}' }
  for ($i=1; $i -le $n; $i++) {
    $tag="cold_${{ matrix.case }}_$i"
    python scripts/run_cold.py --tag $tag --page "$fixtures\$page" --firefox $env:FF --out $outdir
    if ($LASTEXITCODE -ne 0) { throw "run_cold failed for $tag" }
  }
  python scripts/extract_font_metrics.py $outdir
  ```
- Lines 73–81: `actions/upload-artifact@v4`, name `font-cold-${{ matrix.case }}`, paths `artifacts/*.json` and `artifacts/*.txt`, `if: always()`.

No step starts a WebDriver/geckodriver, Remote Agent listener, DevTools protocol endpoint, or any browser-automation service. The only network service in the whole capture is the Python `http.server` started by `run_cold.py`.

## 2. Firefox executable path and version used

- Workflow downloads the official MSI `Firefox Setup 162.0.msi` from `https://ftp.mozilla.org/pub/firefox/releases/162.0/win64/en-US/` (line 33).
- Installs it with `msiexec /qn TARGETDIR=$env:RUNNER_TEMP\Firefox162` (line 43); `run_cold.py` is invoked with `--firefox $env:FF` (line 67), where `$env:FF` is the discovered `firefox.exe` (line 45/49).
- The resulting profiles record the executable as `C:\Program Files\Mozilla Firefox\firefox.exe` in `libs[0].path` (the MSI installed to the default Program Files location; the `TARGETDIR` discovery found that path). `live-symbolized.json` / `repro-symbolized.json` record breakpad id `1E17D5D760F3980C4C4C44205044422E1` for `xul.dll` and `966D63E9303C18464C4C44205044422E1` for `firefox.exe`. The code id prefix `6B106691` decodes to Unix time 1796236945 = 2026-12-02 18:42:25 UTC, consistent with the 162.0 release build; profile `meta.startTime` 1797174454615 ms = 2026-12-13 15:07:34.615 UTC.
- Profile `meta.updateChannel = "release"`, `meta.version = 36` (Gecko profile-format version, **not** the Firefox version). No literal `162.0` string appears in profile string tables; the version is established by the pinned MSI URL (workflow line 33). For contrast, the *local* Path A capture metadata `S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/environment.json` says `"firefox_version": "162.0"` and `"capture_method": "WebDriver BiDi over WebSocket (Firefox 162 Remote Agent) for navigation + page-state polling; startup profiler dump on shutdown"` — that is Path A and must not be attributed to this GHA capture.

## 3. Exact command-line arguments to Firefox

`scripts/run_cold.py` lines 30–32:

```python
p=subprocess.run([a.firefox,'--headless','--new-instance','--no-remote','--profile',prof,
    '--screenshot',shot,'--window-size=1280,942',f'http://127.0.0.1:{port}/{page}'],
    env=env,capture_output=True,text=True,timeout=180)
```

Concretely, per run:

```
<FF> --headless --new-instance --no-remote --profile <RUNNER_TEMP>/profile-cold_<case>_<i> \
     --screenshot <GITHUB_WORKSPACE>/artifacts/shot-cold_<case>_<i>.png \
     --window-size=1280,942 \
     http://127.0.0.1:<9100 + hash(tag) % 500>/<repro.html|live-contributors-2026-12-13.html>
```

Observed page URLs in the profiles confirm the ports: live runs used 9189, 9422, 9162; repro runs used 9274, 9142, 9578 (all within 9100–9599, consistent with line 13). No `--remote-debugging-port`, `--marionette`, `-start-profiling`, or prefs-file argument is passed. `--no-remote` explicitly prevents attaching to an existing browser instance.

## 4. Profiler startup configuration

`scripts/run_cold.py` lines 23–27:

```python
env=dict(os.environ)
env.update(MOZ_PROFILER_STARTUP='1',MOZ_PROFILER_STARTUP_ENTRIES='30000000',
           MOZ_PROFILER_STARTUP_INTERVAL='1',
           MOZ_PROFILER_STARTUP_FEATURES='cpu,js,leaf,stackwalk,responsiveness,ipcmessages,processcpu,seqstyle',
           MOZ_PROFILER_SHUTDOWN=dump)
```

- Startup is via `MOZ_PROFILER_STARTUP=1` **only**; there is no `-start-profiling` CLI flag and no prefs-based profiler setup.
- Requested features: `cpu,js,leaf,stackwalk,responsiveness,ipcmessages,processcpu,seqstyle`.
- Requested interval: 1 ms. Requested buffer: 30,000,000 entries.
- Profile `meta.configuration` in the captured JSONs reads:
  `{'features': ['js', 'seqstyle', 'stackwalk', 'ipcmessages', 'processcpu'], 'threads': ['GeckoMain', 'Compositor', 'Renderer', 'DOM Worker'], 'interval': 1, 'capacity': 33554432, 'activeTabID': 0}`; `meta.interval = 1`, `meta.stackwalk = 1`, `meta.capacity = 33554432` (32 MiB — Firefox clamps/normalizes the requested 30M entries). `cpu`, `leaf`, and `responsiveness` are not listed in the emitted `configuration.features` array even though requested; the recorded set is what the profile itself states.
- `live-symbolized.json`, `repro-symbolized.json`, `live-init-chains.json`, and the metrics summaries are **post-processing outputs**, not capture configuration.

## 5. Screenshot behavior (what triggers paint; any scroll/animation)

- The only screenshot trigger is Firefox's own `--screenshot <path>` command-line mode (run_cold.py line 31). This mode loads the URL, performs the initial paint of the loaded page, writes the PNG, and exits. The harness does not call a screenshot API, does not click, does not scroll, and does not animate anything.
- `fixtures/repro.html` is explicitly a **no-JavaScript** static page: `<title>large server-rendered content-visibility wall (no JS)</title>` and `<h1>contributors wall (no JavaScript)</h1>`; a scan finds zero `<script`, `scroll`, `setTimeout`, `requestAnimationFrame`, `getBoundingClientRect`, or `getComputedStyle` occurrences. Paint comes only from parsing/layout of the 88 `content-visibility:auto` tables.
- `fixtures/live-contributors-2026-12-13.html` is a captured copy of a real site and **does contain page-side JS** that runs inside the browser during load. Most relevant (line numbers are in the extracted fixture, SHA-256 `c34aadb5…`):

  - L644: `requestAnimationFrame(() => requestAnimationFrame(() => {`
  - L656: `const top = () => parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0;`
  - L657–660: `IntersectionObserver` observing every `.cw-part`.
  - L664: `const todo = parts.filter((p) => p.w !== width && !p.el.hidden && !p.cut && p.el.getBoundingClientRect().bottom <= y0).reverse();`
  - L674: `const at = next && next.getBoundingClientRect().top;`
  - L678: `if (next && p.el.getBoundingClientRect().bottom <= y) { const d = next.getBoundingClientRect().top - at; if (Math.abs(d) >= .5) scrollBy(0, d); }`
  - L680: `if (i < todo.length) setTimeout(step, 50);`
  - L686: `const later = () => { clearTimeout(soon); soon = setTimeout(measure, 250); };`
  - L687: `addEventListener("scroll", later, { passive: true });`
  - L688: `if (document.readyState === "complete") later(); else addEventListener("load", later);`
  - L690–692: `ResizeObserver` on the wall wrapper.
  - L787: PostHog analytics script (`capture_pageview`, `autocapture`, `session_recording`) — page-supplied third-party JS.

  This is **page JavaScript**, not harness automation. The GHA profile corroborates that it actually executed: `profile-cold_live_1.json` parent-process content thread `proc6/th0` string table entries 6875–6881 include `'setTimeout handler'`, `'measure (http://127.0.0.1:9189/live-contributors-2026-12-13.html:661:19)[13]'`, `'top (http://127.0.0.1:9189/live-contributors-2026-12-13.html:656:15)[13]'`, and `'Window.getComputedStyle'`. So the **live case is not free of computed-style / bounding-rect DOM probes** — they originate in the page fixture itself. The **repro case is** free of them (zero `getComputedStyle`/`getBoundingClientRect` strings in all three repro profiles).

## 6. Process shutdown and profile export path

- `run_cold.py` line 32 uses `subprocess.run(..., timeout=180)`. Shutdown is not driven by the harness: `--screenshot` mode exits by itself after the screenshot is written. If it did not exit within 180 s, line 34–35 records `rc=-1, stderr='timeout'`; the observed runs all have `rc: 0` and the "You are running in headless mode" stderr tail (see all six `run-*.json`), so no timeout occurred.
- Profiler dump is written **on Firefox shutdown** by the `MOZ_PROFILER_SHUTDOWN=<path>` env var (line 27); `<path>` is `os.path.join(a.outdir, 'profile-%s.json' % a.tag)` (line 18), i.e. `artifacts/profile-cold_<case>_<i>.json`. The script then writes `artifacts/run-cold_<case>_<i>.json` (lines 38–42) and fails if either the return code is nonzero or the profile file is missing (lines 44–45). Screenshots go to `artifacts/shot-cold_<case>_<i>.png` (line 19) but are **not** uploaded — workflow line 79 uploads only `artifacts/*.json` and `artifacts/*.txt`.
- `srv.shutdown()` at line 37 stops the local HTTP server after Firefox exits. The whole process tree is contained in the single `subprocess.run`; no browser is left running.

## 7. Remote control channel: none from the harness

**No WebDriver, Remote Agent listener, BiDi, CDP, DevTools attachment, or any remote-control channel is used by the capture.** Evidence:

- `run_cold.py` imports only `argparse, http.server, os, socket, subprocess, threading, functools, time, json` (line 4). There is no `selenium`, `webdriver`, `websocket`, `requests`, `pychrome`, `playwright`, or similar import; the only outbound interaction is launching Firefox and serving static files.
- The Firefox argv (lines 30–31) contains no `--remote-debugging-port`, `--marionette`, `-remote`, or `-start-profiling`.
- The workflow (lines 27–81) never starts geckodriver/webdriver processes.
- Profile string-table scan across all six profiles: zero hits for `WebDriver`, `Runtime.evaluate`, and `script.evaluate`. Hits for `RemoteAgent` (1), `Marionette` (2), `DevTools` (3+), `WebSocket` (pref strings), and `bidi` (`bidi.edit.*` / `bidi.numeral` prefs) are Firefox's built-in modules/prefs. The specific `RemoteAgent` hit in `profile-cold_live_1.json` at `proc2/th0` string index 5815 sits in a stack:

  ```
  5793 'isInAutomation (moz-extension://9a310967-…/experiment-apis/appConstants.js:59:25)[38]'
  5795 'GetServiceByContractID @mozilla.org/remote/marionette;1'
  5807 'GetServiceByContractID @mozilla.org/remote/agent;1'
  5815 'chrome://remote/content/components/RemoteAgent.sys.mjs'
  ```

  This is the bundled `webcompat@mozilla.org` extension querying `appConstants.isInAutomation`, which lazily loads the RemoteAgent module. It is an internal automation-state check, **not** an active WebDriver/BiDi session: no listener is started, no commands are sent, and no corresponding `evaluate` operation appears in the profiles. The existing audit (`phase5-gha-audit.md`) likewise states this capture "does not pass `--remote-debugging-port`, does not create a BiDi session, and issues no `script.evaluate` or DOM polling."

## 8. DOM polling / script.evaluate / computed-style / DevTools in the capture script

The capture script performs **none** of these. Full body of `run_cold.py` (47 lines) contains no `evaluate`, no DOM access, no `getBoundingClientRect`, no `getComputedStyle`, no browser-side script injection, no DevTools/remote commands. It only: parses args (lines 7–10), starts `ThreadingHTTPServer` (lines 12–16), clears/creates a fresh profile dir (lines 17–22, using `cmd /c rmdir /s /q` for the temp profile), builds the env (lines 23–27), spawns Firefox once (lines 30–32), stops the HTTP server (line 37), and writes the small `run-*.json` record (lines 38–42).

The only computed-style/bounding-rect operations in this evidence set are in the **live page fixture's own JS** (fixture lines 656, 664, 674, 678), documented in §5, and `post-processing` scripts (`extract_font_metrics.py`) only read the emitted profile JSON — they never touch the browser.

## 9. What runs INSIDE the browser vs OUTSIDE

**Outside (harness, Python/pwsh):**

- Workflow: download/install Firefox, set up Python 3.12, loop 3 runs per case, call `extract_font_metrics.py`, upload artifacts.
- `run_cold.py`: local static HTTP server on `127.0.0.1:9100+hash(tag)%500`, fresh temporary Firefox profile per run, env-var profiler configuration, one Firefox subprocess with `--screenshot`, shutdown wait, JSON bookkeeping.
- `extract_font_metrics.py`: reads `profile-*.json` from disk and counts `InitializeFamily`, `FindFontForChar`, `MakeTextRun`, `BuildTextRunsScanner`, `nsTableWrapperFrame::Reflow`, `ContentRangeInserted`, `DoFlushPendingNotifications`, `ProcessReflowCommands`, plus `Styles` marker durations; writes `metrics-summary.json`. No browser interaction.
- Symbolication scripts that produced `live-symbolized.json`, `repro-symbolized.json`, `live-init-chains.json` are offline analysis of the dumped profiles.

**Inside (browser):**

- Firefox's own headless page-load + screenshot pipeline, with the startup profiler sampling parent and content processes.
- For `repro.html`: only static HTML/CSS — parsing, style, layout, and initial paint of the no-JS content-visibility wall.
- For `live-contributors-2026-12-13.html`: in addition to static layout, the page's own scripts execute: theme setup (L10), the finder script (L597 onward: `getComputedStyle`, `getBoundingClientRect`, `IntersectionObserver`, `ResizeObserver`, `scrollBy`, `requestAnimationFrame`, `setTimeout`), and PostHog analytics (L787). These are page-authored effects, not harness-injected probes. Browser-internal add-ons (webcompat extension) also run their normal startup checks (the RemoteAgent module-load stack described in §7).

## 10. Firefox version / build ID extracted from metadata

- Version: **Firefox 162.0**, release channel, win64 en-US MSI (workflow line 33; `meta.updateChannel = 'release'` in profiles).
- `firefox.exe` breakpad id `966D63E9303C18464C4C44205044422E1`, code id `6B10669110c000`.
- `xul.dll` breakpad id `1E17D5D760F3980C4C4C44205044422E1` (the id used in all `*symbolized.json` and `live-init-chains.json`), code id `6B106691aeca000`.
- Code-id timestamp `0x6B106691` = 2026-12-02 18:42:25 UTC; profile capture times 2026-12-13 ~15:07 UTC. These are binary build identifiers, not a Gecko "build ID" string; no explicit `buildID` field exists in the profile JSONs.

## Verdict on "clean capture" expectation

- The **harness is clean**: no BiDi session, no `script.evaluate`, no DevTools attachment, no DOM polling, no computed-style/bounding-rect probes injected by the capture script. The existing Phase-5 audit conclusion (no-BiDi GHA Path B) is correct for the harness.
- Important qualification: the **live case fixture is not probe-free inside the browser** — the page's own JavaScript calls `getComputedStyle`, `getBoundingClientRect`, `scrollBy`, `IntersectionObserver`, `ResizeObserver`, `requestAnimationFrame`, and schedules repeated `setTimeout(measure, 250)` work, and the profile shows `Window.getComputedStyle` executing from that page script. If the investigation requires an absolutely probe-free page, use the `repro` case fixture (`repro.html`), which contains zero JavaScript and zero such probes. Do not attribute the live page's probes to the harness or to BiDi.
- Path A (local, `environment.json`: WebDriver BiDi over WebSocket) and Path B (this GHA capture) remain distinct; conclusions must not be mixed.

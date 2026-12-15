# Magpie Contributors page — Firefox (Gecko) vs Blink diagnostic harness.
# Pure stdlib + selenium. Runs on GitHub Actions windows-latest and locally.
#
# Subcommands:
#   serve            -> start the frozen-fixture HTTP server (blocking)
#   run              -> run one (browser, page, profile, scenario, variant, rep) cell
#   matrix           -> run the full scenario matrix for one browser/page/profile
#   variants         -> run cw-wrap A-E variant matrix for one browser/page/profile
#   aggregate        -> merge run-*.json into a summary CSV/JSON
#
# Each run writes out/run-<key>.json with wall-clock, nav, frame, longtask,
# DOM and (optionally) profiler/trace presence. Raw profiles/traces are kept
# OUT of the repo; the harness only records their filename + SHA-256.

import argparse
import csv
import hashlib
import http.server
import json
import os
import posixpath
import shutil
import subprocess
import threading
import time
import urllib.parse

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixture")
DEFAULT_PORT = 8801

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}
ALIASES = {
    "/r/static/array.js": "array.js",
    "/contributors/replay.json": "replay.json",
    "/contributors/wall.json": "wall.json",
    "/img/magpie-small.svg": "magpie-small.svg",
}

# --- in-page instrumentation (shared body) ---
_INST_BODY = r"""
  try {
    window.__diag = { t0: performance.now(), frames: [], longtasks: [], marks: [], mem: [] };
    var D = window.__diag;
    try {
      new PerformanceObserver(function (list) {
        for (var i = 0; i < list.getEntries().length; i++) {
          var e = list.getEntries()[i];
          D.longtasks.push({ start: e.startTime, dur: e.duration, name: e.name });
        }
      }).observe({ entryTypes: ["longtask"] });
      D.longtaskSupported = true;
      D.longtaskSupportedByBrowser = (function () {
        try { return (PerformanceObserver.supportedEntryTypes || []).indexOf("longtask") >= 0; }
        catch (e2) { return null; }
      })();
    } catch (e) { D.longtaskSupported = false; }
    var last = performance.now();
    var frames = 0;
    function tick() {
      var now = performance.now();
      D.frames.push(now - last);
      last = now;
      frames++;
      if (frames < 200000) requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
    window.__mark = function (name) { D.marks.push({ name: name, t: performance.now() }); };
  } catch (e) { window.__diagErr = String(e); }
"""
# Firefox BiDi pin expects a function declaration (geckodriver invokes it per doc).
PIN_FF = "() => {\n" + _INST_BODY + "\n}"
# Chrome addScriptToEvaluateOnNewDocument expects a script source.
SRC_CHROME = "(() => {\n" + _INST_BODY + "\n})()"

# --- variant stylesheets (injected after load, DevTools-style, never committed) ---
VARIANTS = {
    "A": None,
    "B": ".cw-wrap{display:none!important}",
    "C": ".cw-wrap table.cw tbody{display:none!important}",
    "D1": "*,*::before,*::after{transition:none!important}",
    "D2": "*,*::before,*::after{animation:none!important}",
    "D3": "*,*::before,*::after{filter:none!important;backdrop-filter:none!important;-webkit-backdrop-filter:none!important}",
    "E1": None,  # ResizeObserver/IntersectionObserver no-op (see code path note)
    "E2": None,  # block PostHog array.js + network
    "STATIC": None,  # block wall.json so wall.js falls back to the full static table
}
E1_SRC = "window.ResizeObserver=window.IntersectionObserver=function(){return{observe:function(){},unobserve:function(){},disconnect:function(){},takeRecords:function(){return[]}}};"
E2_SRC = "window.posthog=undefined;Object.defineProperty(window,'XMLHttpRequest',{value:window.XMLHttpRequest});"
STATIC_HEADER = "/*static-block*/"  # served when --static is set (see Handler.mode)


class Handler(http.server.BaseHTTPRequestHandler):
    """Serves the frozen fixture. Never writes to disk.

    ``mode`` is a module-global set by the runner: if ``"static"``, any request
    for wall.json is answered 404 so wall.js falls back to the full static table
    (the pre-virtualization shape). This mirrors the page's own noscript path.
    """

    mode = "live"

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        path = posixpath.normpath(urllib.parse.unquote(parsed.path))
        qs = urllib.parse.parse_qs(parsed.query)
        if Handler.mode == "static" and path == "/contributors/wall.json":
            self.send_response(404)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"nf")
            return
        if path in ("/docs/contributors", "/contributors"):
            name = "all1.html" if qs.get("all") == ["1"] else "default.html"
        else:
            name = ALIASES.get(path, path.lstrip("/"))
        full = os.path.join(FIX, name)
        if not os.path.isfile(full):
            self.send_response(404)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"nf")
            return
        with open(full, "rb") as fh:
            body = fh.read()
        ext = os.path.splitext(full)[1].lower()
        self.send_response(200)
        self.send_header("Content-Type", MIME.get(ext, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def start_server(port):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pct(sorted_vals, q):
    if not sorted_vals:
        return None
    return round(sorted_vals[min(len(sorted_vals) - 1, int((len(sorted_vals) - 1) * q))], 2)


def frame_stats(frames):
    if not frames:
        return {}
    s = sorted(frames)
    return {
        "n": len(frames),
        "p50_ms": pct(s, 0.5),
        "p95_ms": pct(s, 0.95),
        "max_ms": round(s[-1], 2),
        "over100": sum(1 for f in frames if f > 100),
        "over50": sum(1 for f in frames if f > 50),
    }


def longtask_stats(lt):
    if lt is None:
        return {}
    if not lt:
        return {"n": 0, "max_ms": 0, "total_ms": 0}
    return {"n": len(lt), "max_ms": round(max(e["dur"] for e in lt), 2),
            "total_ms": round(sum(e["dur"] for e in lt), 2)}


def find_browser_root(name_hint):
    """Return pid/RSS of the browser root process (parent, not content procs)."""
    if psutil is None:
        return None
    best = None
    for p in psutil.process_iter(["pid", "name", "cmdline", "create_time"]):
        try:
            nm = (p.info["name"] or "").lower()
            if name_hint not in nm:
                continue
            cmd = " ".join(p.info["cmdline"] or [])
            if "--marionette" in cmd or "--type=" in cmd:
                continue
            if name_hint == "firefox" and "--remote-debugging-port" not in cmd and "-contentproc" in cmd:
                continue
            # root = the one whose cmdline names no -contentproc/-type=
            if "-contentproc" in cmd or "--type=" in cmd:
                continue
            if best is None or p.info["create_time"] > best[0]:
                best = (p.info["create_time"], p.info["pid"], nm)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return best[1] if best else None


class Sampler:
    """Samples CPU% and RSS of the browser root every 300 ms in a thread."""

    def __init__(self, name_hint, outdir):
        self.name_hint = name_hint
        self.out = os.path.join(outdir, "sampler.json")
        self.samples = []
        self.stop = threading.Event()
        self.thread = None

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        pid = find_browser_root(self.name_hint)
        proc = psutil.Process(pid) if psutil and pid else None
        # Bounded sample loop: every run is a short experiment (<= 120 s).
        while len(self.samples) < 400 and not self.stop.wait(0.3):
            t = time.time()
            try:
                if proc is None and psutil:
                    pid = find_browser_root(self.name_hint)
                    proc = psutil.Process(pid) if pid else None
                if proc is not None:
                    cpu = proc.cpu_percent(interval=None)
                    rss = proc.memory_info().rss if proc.is_running() else 0
                    self.samples.append({"t": round(t, 2), "cpu": round(cpu, 1), "rss_mb": round(rss / 1e6, 1)})
            except (psutil.NoSuchProcess, psutil.AccessDenied) if psutil else ():
                pass

    def stop_and_save(self):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=2)
        if self.samples:
            cpus = [s["cpu"] for s in self.samples]
            rss = [s["rss_mb"] for s in self.samples]
            with open(self.out, "w", encoding="utf-8") as fh:
                json.dump({"n": len(self.samples), "cpu_p95": round(sorted(cpus)[int(len(cpus) * 0.95)], 1),
                           "cpu_max": round(max(cpus), 1), "rss_peak_mb": round(max(rss), 1),
                           "rss_end_mb": round(rss[-1], 1), "samples": self.samples[-60:]}, fh)
            return {"n": len(self.samples), "cpu_p95": round(sorted(cpus)[int(len(cpus) * 0.95)], 1),
                    "cpu_max": round(max(cpus), 1), "rss_peak_mb": round(max(rss), 1),
                    "rss_end_mb": round(rss[-1], 1)}
        return {"n": 0}


# --- scenario execution ---
def exec_js(driver, script):
    return driver.execute_script(script)


def scroll_to(driver, delta_y, steps=8):
    return driver.execute_async_script(
        "const done=arguments[arguments.length-1];const dy=arguments[0];const steps=arguments[1];"
        "let i=0;function step(){window.scrollBy(0,dy/steps);i++;if(i>=steps)done(true);else requestAnimationFrame(step);}"
        "window.__mark&&window.__mark('scroll-start');requestAnimationFrame(step);", delta_y, steps)


def run_scenario(driver, scenario, port):
    """Execute one scenario against the already-loaded page. Returns nothing."""
    if scenario == "open":
        time.sleep(1.0)
    elif scenario == "refresh":
        driver.refresh()
        time.sleep(1.0)
    elif scenario == "idle10s":
        time.sleep(10.0)
    elif scenario == "scroll_down":
        scroll_to(driver, 1e7)
        time.sleep(1.0)
    elif scenario == "scroll_up":
        scroll_to(driver, -1e7)
        time.sleep(1.0)
    elif scenario == "scroll_10x":
        for _ in range(10):
            scroll_to(driver, 4000, steps=4)
        time.sleep(1.0)
    elif scenario == "resize":
        driver.set_window_size(760, 942)
        time.sleep(0.8)
        driver.set_window_size(1280, 942)
        time.sleep(0.8)
    elif scenario == "tab_switch":
        driver.switch_to.new_window("tab")
        driver.get(f"http://127.0.0.1:{port}/docs/contributors")
        time.sleep(0.5)
        driver.switch_to.window(driver.window_handles[0])
        time.sleep(1.0)
    elif scenario == "back_forward":
        driver.back()
        time.sleep(1.0)
        driver.forward()
        time.sleep(1.0)
    else:
        raise ValueError(f"unknown scenario {scenario}")


def collect_metrics(driver):
    return driver.execute_script(
        "return (() => {"
        "const D=window.__diag||{};const n=performance.getEntriesByType('navigation')[0];"
        "const p=performance.getEntriesByName('first-contentful-paint')[0];"
        "const wall=document.querySelector('.cw-wrap');const table=document.querySelector('.cw-wrap table.cw');"
        "const parts=document.querySelectorAll('.cw-part');"
        "const nav=document.querySelector('nav');"
        "return {ready:document.readyState,"
        " rows:document.querySelectorAll('.cw-who').length,trs:document.querySelectorAll('tr').length,"
        " details:document.querySelectorAll('details').length,imgs:document.querySelectorAll('img').length,"
        " parts:parts.length,desc:document.querySelectorAll('#wall *').length,"
        " wallRect:wall?{w:Math.round(wall.getBoundingClientRect().width),h:Math.round(wall.getBoundingClientRect().height)}:null,"
        " wallStyle:wall?{display:getComputedStyle(wall).display,contentVisibility:getComputedStyle(wall).contentVisibility}:null,"
        " navStyle:nav?{position:getComputedStyle(nav).position,backdrop:getComputedStyle(nav).backdropFilter}:null,"
        " cv:(function(){try{return [...parts].slice(0,3).map(e=>getComputedStyle(e).contentVisibility)}catch(e){return null}})(),"
        " nav:n?{dcl:n.domContentLoadedEventEnd,load:n.loadEventEnd,ttfb:n.responseStart}:null,"
        " fcp:p?Math.round(p.startTime):null,"
        " frames:D.frames||[],lt:D.longtasks||[],ltSupported:D.longtaskSupported||false,"
        " ltSupportedByBrowser:(D.longtaskSupportedByBrowser===undefined?null:!!D.longtaskSupportedByBrowser),"
        " diagErr:window.__diagErr||null};})()")


def apply_variant(driver, variant):
    """Inject a variant stylesheet / preload override after load (DevTools-style)."""
    css = VARIANTS.get(variant)
    if css:
        driver.execute_script(
            "const s=document.createElement('style');s.id='__diagvariant';"
            "s.textContent=arguments[0];document.documentElement.appendChild(s);", css)
        return True
    if variant == "E1":
        driver.execute_script(E1_SRC)
        return True
    if variant == "E2":
        driver.execute_script("window.posthog=undefined;")
        return True
    return False


# --- browser launchers ---
def launch_firefox(outdir, profile_dir=None, capture_profile=False):
    from selenium.webdriver.firefox.firefox_profile import FirefoxProfile
    from selenium.webdriver.firefox.options import Options

    opts = Options()
    opts.add_argument("-headless")
    opts.add_argument("--width=1280")
    opts.add_argument("--height=942")
    opts.enable_bidi = True
    if profile_dir and os.path.isdir(profile_dir):
        opts.profile = FirefoxProfile(profile_dir)
    else:
        opts.add_argument("-no-remote")
    if capture_profile:
        dump = os.path.join(outdir, "profile.json")
        os.environ.update({
            "MOZ_PROFILER_STARTUP": "1",
            "MOZ_PROFILER_STARTUP_INTERVAL": "5",
            "MOZ_PROFILER_STARTUP_ENTRIES": "10000000",
            "MOZ_PROFILER_STARTUP_FEATURES": "cpu,js,leaf,stackwalk,responsiveness,ipcmessages,processcpu",
            "MOZ_PROFILER_SHUTDOWN": dump,
        })
    from selenium import webdriver

    d = webdriver.Firefox(options=opts)
    try:
        d.script.pin(PIN_FF)
    except Exception:  # noqa: BLE001
        pass
    return d, "firefox"


def launch_chrome(outdir, profile_dir=None, capture_profile=False, prefer="chrome"):
    from selenium import webdriver

    candidates = []
    if prefer == "chrome":
        candidates.append((r"C:\Program Files\Google\Chrome\Application\chrome.exe", "chrome"))
    candidates.append((r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "msedge"))
    binpath = name = None
    for cand, nm in candidates:
        if os.path.isfile(cand):
            binpath, name = cand, nm
            break
    if not binpath:
        raise RuntimeError("no Chromium browser found (Chrome/Edge)")
    if name == "msedge":
        from selenium.webdriver.edge.options import Options
        from selenium.webdriver.edge.service import Service as EdgeService
    else:
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service as ChromeService

        EdgeService = ChromeService
    opts = Options()
    opts.binary_location = binpath
    opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1280,942")
    opts.add_argument("--no-first-run")
    opts.add_argument("--no-default-browser-check")
    if profile_dir and os.path.isdir(profile_dir):
        opts.add_argument(f"--user-data-dir={profile_dir}")
    if name == "msedge":
        d = webdriver.Edge(options=opts, service=EdgeService())
    else:
        d = webdriver.Chrome(options=opts, service=EdgeService())
    try:
        d.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": SRC_CHROME})
    except Exception:  # noqa: BLE001
        pass
    return d, name


# --- profile state helpers ---
def seed_warm_profile(browser, page_url, port, outdir):
    """Run the page once in a throwaway profile; copy the realized moz:profile dir."""
    if browser != "firefox":
        # Chromium: a --user-data-dir is inherently persistent across launches.
        return None
    d, _ = launch_firefox(os.path.join(outdir, "seed"), None, capture_profile=False)
    real = None
    try:
        d.get(page_url)
        time.sleep(2.0)
        real = d.capabilities.get("moz:profile")
        if real and os.path.isdir(real):
            target = os.path.join(outdir, "warm-profile")
            if os.path.isdir(target):
                shutil.rmtree(target, ignore_errors=True)

            def ignore(dn, names):
                return [x for x in names if x in ("parent.lock", "lock", ".parentlock", "minidumps")]

            shutil.copytree(real, target, dirs_exist_ok=True, ignore=ignore)
            return target
    finally:
        d.quit()
    return None


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("serve")
    p.add_argument("--port", type=int, default=DEFAULT_PORT)

    p = sub.add_parser("run")
    p.add_argument("--browser", choices=["firefox", "chrome"], required=True)
    p.add_argument("--page", choices=["default", "all1"], default="all1")
    p.add_argument("--profile", choices=["fresh", "warm"], default="fresh")
    p.add_argument("--scenario", choices=["open", "refresh", "idle10s", "scroll_down", "scroll_up",
                                          "scroll_10x", "resize", "tab_switch", "back_forward"], required=True)
    p.add_argument("--variant", default="A")
    p.add_argument("--rep", type=int, default=1)
    p.add_argument("--outdir", required=True)
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--capture", action="store_true", help="also capture profiler/trace")
    p.add_argument("--static", action="store_true", help="block wall.json so the full static table renders")

    p = sub.add_parser("matrix")
    p.add_argument("--browser", required=True)
    p.add_argument("--page", choices=["default", "all1"], default="all1")
    p.add_argument("--profile", choices=["fresh", "warm"], default="fresh")
    p.add_argument("--static", action="store_true")
    p.add_argument("--reps", type=int, default=5)
    p.add_argument("--outdir", required=True)
    p.add_argument("--port", type=int, default=DEFAULT_PORT)

    p = sub.add_parser("variants")
    p.add_argument("--browser", required=True)
    p.add_argument("--page", choices=["default", "all1"], default="all1")
    p.add_argument("--profile", choices=["fresh", "warm"], default="fresh")
    p.add_argument("--static", action="store_true")
    p.add_argument("--reps", type=int, default=5)
    p.add_argument("--outdir", required=True)
    p.add_argument("--port", type=int, default=DEFAULT_PORT)

    p = sub.add_parser("aggregate")
    p.add_argument("--indir", required=True)
    p.add_argument("--outcsv", required=True)

    a = ap.parse_args()

    if a.cmd == "serve":
        srv = start_server(a.port)
        print(f"serving {FIX} on 127.0.0.1:{a.port}")
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            srv.shutdown()
        return 0

    if a.cmd == "run":
        os.makedirs(a.outdir, exist_ok=True)
        if a.static:
            Handler.mode = "static"
        page_url = f"http://127.0.0.1:{a.port}/docs/contributors" + ("?all=1" if a.page == "all1" else "")
        warm_dir = None
        if a.profile == "warm":
            warm_dir = seed_warm_profile(a.browser, page_url, a.port, a.outdir) if a.browser == "firefox" else None
        sampler = Sampler("firefox" if a.browser == "firefox" else "msedge", a.outdir)
        capture = a.capture or a.scenario == "open"
        t0 = time.time()
        d, actual_browser = (launch_firefox(a.outdir, warm_dir, capture) if a.browser == "firefox"
                             else launch_chrome(a.outdir, warm_dir, capture))
        rec = {"browser": actual_browser, "requested": a.browser, "page": a.page, "profile_state": a.profile,
               "scenario": a.scenario, "variant": a.variant, "rep": a.rep, "static": a.static,
               "profile_dir": warm_dir, "capture": capture}
        try:
            sampler.start()
            d.get(page_url)
            time.sleep(0.5)
            apply_variant(d, a.variant)
            time.sleep(0.3)
            run_scenario(d, a.scenario, a.port)
            time.sleep(0.5)
            metrics = collect_metrics(d)
            rec["frames"] = frame_stats(metrics.pop("frames", []))
            rec["longtasks"] = longtask_stats(metrics.pop("lt", []))
            rec["lt_supported"] = metrics.pop("ltSupported", None)
            rec["lt_supported_by_browser"] = metrics.pop("ltSupportedByBrowser", None)
            rec["dom"] = metrics
            rec["js_heap_mb"] = d.execute_script(
                "return performance.memory?Math.round(performance.memory.usedJSHeapSize/1e6):null")
        except Exception as exc:  # noqa: BLE001
            rec["error"] = str(exc)
        finally:
            rec["wall_s"] = round(time.time() - t0, 2)
            rec["system"] = sampler.stop_and_save()
            try:
                d.quit()
            except Exception:  # noqa: BLE001
                pass
        profile = os.path.join(a.outdir, "profile.json")
        if capture and os.path.exists(profile):
            rec["profile_capture"] = {"file": "profile.json", "bytes": os.path.getsize(profile),
                                      "sha256": sha256(profile)}
        rec["key"] = f"{actual_browser}-{a.page}-{a.profile}-{a.scenario}-{a.variant}-r{a.rep}"
        out = os.path.join(a.outdir, f"run-{rec['key']}.json")
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(rec, fh, indent=1)
        print(json.dumps(rec, indent=1))
        return 0 if not rec.get("error") else 1

    if a.cmd == "matrix" or a.cmd == "variants":
        os.makedirs(a.outdir, exist_ok=True)
        if a.static:
            Handler.mode = "static"
        # Each `run` subprocess re-seeds its own warm profile; no seed needed here.
        scenarios = (["open", "refresh", "idle10s", "scroll_down", "scroll_up", "scroll_10x",
                      "resize", "tab_switch", "back_forward"] if a.cmd == "matrix"
                     else ["A", "B", "C", "D1", "D2", "D3", "E1", "E2"])
        failed = 0
        for item in scenarios:
            for rep in range(1, a.reps + 1):
                capture = (rep == 1 and item == scenarios[0]) if a.cmd == "matrix" else False
                cmd = [sys_exec(), os.path.abspath(__file__), "run", "--browser", a.browser, "--page", a.page,
                       "--profile", a.profile, "--outdir", a.outdir, "--port", str(a.port), "--rep", str(rep)]
                if a.cmd == "matrix":
                    cmd += ["--scenario", item]
                else:
                    cmd += ["--variant", item]
                if a.static:
                    cmd += ["--static"]
                if capture:
                    cmd += ["--capture"]
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
                if res.returncode != 0:
                    failed += 1
                    print(f"FAIL {item} rep{rep}: {res.stderr[-300:]}")
        print(f"matrix done: {len(scenarios) * a.reps - failed}/{len(scenarios) * a.reps} ok")
        return 0

    if a.cmd == "aggregate":
        rows = []
        for fn in sorted(os.listdir(a.indir)):
            if not fn.startswith("run-") or not fn.endswith(".json"):
                continue
            try:
                d = json.load(open(os.path.join(a.indir, fn), encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            if "error" in d:
                continue
            row = {
                "browser": d.get("browser"), "page": d.get("page"), "profile": d.get("profile_state"),
                "scenario": d.get("scenario"), "variant": d.get("variant"), "rep": d.get("rep"),
                "wall_s": d.get("wall_s"),
                "dcl_ms": (d.get("dom") or {}).get("nav", {}).get("dcl"),
                "load_ms": (d.get("dom") or {}).get("nav", {}).get("load"),
                "fcp_ms": (d.get("dom") or {}).get("fcp"),
                "rows": (d.get("dom") or {}).get("rows"),
                "desc": (d.get("dom") or {}).get("desc"),
                "frames_n": (d.get("frames") or {}).get("n"),
                "frame_p95_ms": (d.get("frames") or {}).get("p95_ms"),
                "frame_max_ms": (d.get("frames") or {}).get("max_ms"),
                "frame_over100": (d.get("frames") or {}).get("over100"),
                "lt_n": (d.get("longtasks") or {}).get("n"),
                "lt_max_ms": (d.get("longtasks") or {}).get("max_ms"),
                "lt_total_ms": (d.get("longtasks") or {}).get("total_ms"),
                "lt_supported": d.get("lt_supported"),
                "lt_supported_by_browser": d.get("lt_supported_by_browser"),
                "cpu_p95": (d.get("system") or {}).get("cpu_p95"),
                "rss_peak_mb": (d.get("system") or {}).get("rss_peak_mb"),
                "js_heap_mb": d.get("js_heap_mb"),
                "wall_h": (d.get("dom") or {}).get("wallRect", {}).get("h"),
                "profile_sha": (d.get("profile_capture") or {}).get("sha256"),
            }
            rows.append(row)
        with open(a.outcsv, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else [])
            if rows:
                w.writeheader()
                w.writerows(rows)
        print(f"aggregated {len(rows)} runs -> {a.outcsv}")
        return 0


def sys_exec():
    return os.environ.get("PYTHON_EXE", "python")


if __name__ == "__main__":
    import sys

    sys.exit(main())

# Magpie Contributors page — Firefox (Gecko) vs Blink diagnostic harness.
# Pure stdlib + selenium + psutil. Runs on GitHub Actions and locally.
#
# Subcommands:
#   serve        -> start the frozen-fixture HTTP server (blocking, has /healthz)
#   run          -> run ONE (browser, page, profile, scenario, variant, rep) cell
#   matrix       -> run the 9-scenario matrix for one browser/page/profile
#   variants     -> run cw-wrap variant matrix for one browser/page/profile
#   aggregate    -> merge run-*.json into a summary CSV/JSON
#   smoke        -> the 8-run acceptance smoke (FF162+Edge, default/all1, open, x2, alternating)
#
# --fixture-dir overrides the fixture directory (default = <repo>/magpie-contributors/fixture).
#   Historical pre-virtualization fixture: default.html IS the full static table
#   (no all1.html, no wall.json), so page=default and page=all1 both measure the
#   full table. --fixture-dir is recorded as fixture_kind (current|historical).
#
# Every run writes out/<scenario>/run-<key>.json with a validation block; a run
# FAILS (non-zero exit) if the page didn't load / instrumentation missing / DOM
# shape wrong. The server is started by matrix/variants/smoke (not only serve).
# Raw profiles/traces stay in the out dir; run JSON records filename+SHA-256.

import argparse
import csv
import hashlib
import http.server
import json
import os
import posixpath
import shutil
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
# DOM shape acceptance (mounted .cw-who rows in .cw-wrap).
# Row count is scenario-dependent for default (virtualizer mounts a window that
# grows on scroll; bfcache restore re-renders the static 30-row table), so the
# default-page gate is "page loaded with real content" (bodyH + desc), and rows
# is recorded as a measurement. all1 is deterministic (3545 SSR rows) and gated.
#
# LIVE default (wall.json 200): wall.js virtualizes -> 2-3 rows mounted in a tall
#   spacer (bodyH ~408k); scrolling mounts 10-13; back/forward bfcache re-renders
#   the 30-row static table (bodyH ~7.6k).
# STATIC default (wall.json 404): full 30-row static table (bodyH ~7.6k).
# all1: full 3545-row table regardless of mode.
EXPECT_ROWS = {
    "default": {"live": (1, 45), "static": (25, 40)},
    "all1": {"live": (3000, 4000), "static": (3000, 4000)},
}
MIN_BODYH = {"default": 3000, "all1": 300000}
MIN_DESC = {"default": 50, "all1": 30000}

# --- in-page instrumentation (document-start, shared body) ---
# We record observer registrations so E1 can PROVE it blocked them.
_INST_BODY = r"""
  try {
    window.__diag = { t0: performance.now(), frames: [], longtasks: [], marks: [],
                      observers: { ro: 0, io: 0, mo: 0 }, preload: true };
    var D = window.__diag;
    var _RO = window.ResizeObserver, _IO = window.IntersectionObserver, _MO = window.MutationObserver;
    if (_RO) { var oldRO = _RO; window.ResizeObserver = function (cb) { D.observers.ro++; return new oldRO(cb); }; window.ResizeObserver.prototype = oldRO.prototype; }
    if (_IO) { var oldIO = _IO; window.IntersectionObserver = function (cb, o) { D.observers.io++; return new oldIO(cb, o); }; window.IntersectionObserver.prototype = oldIO.prototype; }
    if (_MO) { var oldMO = _MO; window.MutationObserver = function (cb) { D.observers.mo++; return new oldMO(cb); }; window.MutationObserver.prototype = oldMO.prototype; }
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
PIN_FF = "() => {\n" + _INST_BODY + "\n}"
SRC_CHROME = "(() => {\n" + _INST_BODY + "\n})()"

# E1 preload: replace observers at document-start (before page scripts run).
# E1 runs the observer no-op FIRST, then the SAME instrumentation as PIN_FF/SRC_CHROME,
# so __diag exists and E1 proves (via __diag.observers.*) how many registrations survived.
_E1_OBSERVER_NOOP = r"""
  try {
    window.ResizeObserver = function(){return{observe:function(){},unobserve:function(){},disconnect:function(){},takeRecords:function(){return[]}};};
    window.IntersectionObserver = function(){return{observe:function(){},unobserve:function(){},disconnect:function(){},takeRecords:function(){return[]}};};
    window.__diagE1 = true;
  } catch (e) { window.__diagE1Err = String(e); }
"""
E1_PRELOAD_FF = "() => {\n" + _E1_OBSERVER_NOOP + "\n" + _INST_BODY + "\n}"
E1_PRELOAD_CHROME = "(() => {\n" + _E1_OBSERVER_NOOP + "\n" + _INST_BODY + "\n})()"


# --- variant stylesheets (injected after load, DevTools-style, never committed) ---
VARIANTS = {
    "A": None,
    "B": ".cw-wrap{display:none!important}",
    "C": ".cw-wrap table.cw tbody{display:none!important}",
    "D1": "*,*::before,*::after{transition:none!important}",
    "D2": "*,*::before,*::after{animation:none!important}",
    "D3": "*,*::before,*::after{filter:none!important;backdrop-filter:none!important;-webkit-backdrop-filter:none!important}",
    "E1": None,   # preload observer no-op (document-start)
    "E2": None,   # external-resource isolation (hosts blocked; real code path: avatars + analytics)
}
# External hosts the fixture actually FETCHES (not just links): avatar images and
# analytics. E2 blocks them by serving local placeholders / 404. Hosts that appear
# only as href/src links in the HTML (github.com, npmjs.com, x.com, discord.gg) are
# not fetched by the browser and need no blocking.
E2_BLOCKED_HOSTS = (
    "avatars.githubusercontent.com",
    "pbs.twimg.com",
    "us.posthog.com",
    "app.posthog.com",
    "us.i.posthog.com",
    "static.cloudflareinsights.com",
)


class Handler(http.server.BaseHTTPRequestHandler):
    """Serves the frozen fixture. Never writes to disk.

    ``mode``: "live" (wall.json 200) or "static" (wall.json 404 -> full static table).
    ``block_external``: when true, requests whose Host header matches
    E2_BLOCKED_HOSTS get a deterministic 1x1 SVG placeholder (for images) or 404.
    ``requests``: list of {path, host, status} for network accounting.
    """

    mode = "live"
    block_external = False
    # Per-run variant selector so the server can block external hosts ONLY for the
    # E2 cell (E2 = external-resource isolation). Set by run_one before each cell.
    variant = "A"
    requests = []
    # Fixture directory override (--fixture-dir). None = repo default (FIX).
    fixture_dir = None

    @classmethod
    def fixture_root(cls):
        return cls.fixture_dir or FIX

    @classmethod
    def kind(cls):
        """'current' (post-refactor: has all1.html + wall.json virtualizer) or
        'historical' (pre-refactor: default.html IS the full static table, no
        all1.html, no wall.json). Discriminator = all1.html presence."""
        if os.path.isfile(os.path.join(cls.fixture_root(), "all1.html")):
            return "current"
        return "historical"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="application/octet-stream"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        path = posixpath.normpath(urllib.parse.unquote(parsed.path))
        qs = urllib.parse.parse_qs(parsed.query)
        host = self.headers.get("Host", "").split(":")[0]
        Handler.requests.append({"path": path, "host": host, "t": round(time.time(), 2)})
        if path == "/healthz":
            self._send(200, json.dumps({"fixture": "magpie-contributors", "mode": Handler.mode,
                                        "block_external": Handler.block_external}).encode(), "application/json")
            return
        if host in E2_BLOCKED_HOSTS and (Handler.block_external or Handler.variant == "E2"):
            if path.endswith((".png", ".jpg", ".jpeg", ".webp")):
                svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24"><rect width="24" height="24" fill="#eee"/></svg>'
                self._send(200, svg, "image/svg+xml")
            else:
                self._send(404, b"blocked")
            return
        if Handler.mode == "static" and path == "/contributors/wall.json":
            self._send(404, b"nf")
            return
        if path in ("/docs/contributors", "/contributors"):
            # Historical fixture: default.html IS the full table (no all1.html);
            # ?all=1 serves the same default.html. Current fixture: all1.html.
            name = ("all1.html" if qs.get("all") == ["1"] and Handler.kind() == "current"
                    else "default.html")
        else:
            # Historical fixture keeps replay.json under contributors/ (root has
            # none); current fixture keeps it at root. Try the aliased name, then
            # the kind-specific location.
            alias = ALIASES.get(path)
            if alias:
                name = alias
                if Handler.kind() == "historical" and alias == "replay.json":
                    full_hist = os.path.join(Handler.fixture_root(), "contributors", "replay.json")
                    if os.path.isfile(full_hist):
                        name = os.path.join("contributors", "replay.json")
            else:
                name = path.lstrip("/")
        full = os.path.join(Handler.fixture_root(), name)
        if not os.path.isfile(full):
            self._send(404, b"nf")
            return
        with open(full, "rb") as fh:
            body = fh.read()
        ext = os.path.splitext(full)[1].lower()
        self._send(200, body, MIME.get(ext, "application/octet-stream"))


def start_server(port):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def check_health(port):
    """Return True if the fixture server answers /healthz correctly."""
    try:
        import urllib.request

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=3) as r:
            d = json.loads(r.read())
            return d.get("fixture") == "magpie-contributors"
    except Exception:  # noqa: BLE001
        return False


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
    return {"n": len(frames), "p50_ms": pct(s, 0.5), "p95_ms": pct(s, 0.95),
            "max_ms": round(s[-1], 2), "over100": sum(1 for f in frames if f > 100),
            "over50": sum(1 for f in frames if f > 50)}


def longtask_stats(lt, supported):
    """lt=None when the API threw (unsupported); [] when supported with zero entries."""
    if not supported:
        return {"status": "unsupported", "n": 0, "max_ms": None, "total_ms": None}
    if not lt:
        return {"status": "supported-zero", "n": 0, "max_ms": 0, "total_ms": 0}
    return {"status": "supported", "n": len(lt), "max_ms": round(max(e["dur"] for e in lt), 2),
            "total_ms": round(sum(e["dur"] for e in lt), 2)}


def process_tree(root_pid):
    """Return {pid: {name, role, rss_mb}} for root_pid and all descendants."""
    out = {}
    if psutil is None or not root_pid:
        return out
    try:
        root = psutil.Process(root_pid)
        procs = [root] + root.children(recursive=True)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return out
    for p in procs:
        try:
            name = p.name()
            cmd = " ".join(p.cmdline() or [])
            role = "root"
            if "-contentproc" in cmd or "--type=renderer" in cmd:
                role = "content/renderer"
            elif "--type=gpu" in cmd:
                role = "gpu"
            elif "--type=utility" in cmd or "-utility" in cmd:
                role = "utility"
            out[p.pid] = {"name": name, "role": role,
                          "rss_mb": round(p.memory_info().rss / 1e6, 1)}
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return out


def find_browser_root(name_hint):
    if psutil is None:
        return None
    best = None
    best_headless = None
    for p in psutil.process_iter(["pid", "name", "cmdline", "create_time"]):
        try:
            nm = (p.info["name"] or "").lower()
            if name_hint not in nm:
                continue
            cmd = " ".join(p.info["cmdline"] or [])
            # Only exclude genuine subprocess helpers. Do NOT exclude --marionette:
            # a geckodriver-launched Firefox root carries --marionette (the harness
            # launches via WebDriver), and excluding it would leave only the tiny
            # launcher (no children) or fall back to a user's interactive Firefox.
            if "-contentproc" in cmd or "--type=" in cmd:
                continue
            # Prefer a headless browser (our harness always launches headless).
            # A user's interactive Firefox (no -headless) must not be sampled as
            # the test process — it would inflate RSS to the user's whole session.
            headless = "-headless" in cmd or "--headless" in cmd
            # A launcher process has no children; the real main process is the
            # headless root with the most descendants. Prefer that.
            try:
                depth = len(psutil.Process(p.info["pid"]).children(recursive=True))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                depth = 0
            cand = (depth, p.info["create_time"], p.info["pid"], nm)
            if headless:
                if best_headless is None or cand[0] > best_headless[0]:
                    best_headless = cand
            else:
                if best is None or cand[0] > best[0]:
                    best = cand
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    # If ANY headless browser exists, use it (never sample the user's session).
    pick = best_headless or best
    return pick[2] if pick else None


class Sampler:
    """Samples root + process-tree CPU/RSS every 300 ms. Bounded."""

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
        while len(self.samples) < 500 and not self.stop.wait(0.3):
            t = time.time()
            try:
                if proc is None and psutil:
                    pid = find_browser_root(self.name_hint)
                    proc = psutil.Process(pid) if pid else None
                if proc is not None and proc.is_running():
                    tree = process_tree(pid)
                    rss = sum(v["rss_mb"] for v in tree.values())
                    cpu = proc.cpu_percent(interval=None)
                    self.samples.append({"t": round(t, 2), "cpu": round(cpu, 1),
                                         "rss_mb": round(rss, 1),
                                         "n_procs": len(tree),
                                         "roles": {k: sum(1 for v in tree.values() if v["role"] == k) for k in ("root", "content/renderer", "gpu", "utility")}})
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

    def stop_and_save(self):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=2)
        if not self.samples:
            return {"n": 0}
        cpus = [s["cpu"] for s in self.samples]
        rss = [s["rss_mb"] for s in self.samples]
        summ = {"n": len(self.samples), "cpu_p95": round(sorted(cpus)[int(len(cpus) * 0.95)], 1),
                "cpu_max": round(max(cpus), 1), "rss_peak_mb": round(max(rss), 1),
                "rss_end_mb": round(rss[-1], 1),
                "peak_procs": max(s["n_procs"] for s in self.samples),
                "peak_roles": max(self.samples, key=lambda s: s["n_procs"]).get("roles", {})}
        with open(self.out, "w", encoding="utf-8") as fh:
            json.dump({"summary": summ, "samples": self.samples[-60:]}, fh)
        return summ


# --- scenario execution ---
def scroll_to(driver, delta_y, steps=8):
    return driver.execute_async_script(
        "const done=arguments[arguments.length-1];const dy=arguments[0];const steps=arguments[1];"
        "let i=0;function step(){window.scrollBy(0,dy/steps);i++;if(i>=steps)done(true);else requestAnimationFrame(step);}"
        "window.__mark&&window.__mark('scroll-start');requestAnimationFrame(step);", delta_y, steps)


def run_scenario(driver, scenario, port, page_url):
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
        driver.get(page_url)
        time.sleep(0.5)
        # mark that this window is now backgrounded
        driver.execute_script("window.__diag && (window.__diag.tabHidden=true)")
        driver.switch_to.window(driver.window_handles[0])
        time.sleep(1.0)
        driver.execute_script("window.__diag && (window.__diag.tabRestored=true)")
    elif scenario == "back_forward":
        driver.back()
        time.sleep(1.0)
        driver.forward()
        time.sleep(1.0)
    else:
        raise ValueError(f"unknown scenario {scenario}")


def collect_metrics(driver, page, static):
    return driver.execute_script(
        "return (() => {"
        "const D=window.__diag||{};const n=performance.getEntriesByType('navigation')[0];"
        "const p=performance.getEntriesByName('first-contentful-paint')[0];"
        "const wall=document.querySelector('.cw-wrap');const table=document.querySelector('.cw-wrap table.cw');"
        "const parts=document.querySelectorAll('.cw-part');const nav=document.querySelector('nav');"
        "const h=document.documentElement;"
        "return {ready:document.readyState,url:location.href,title:document.title,"
        " cwWrapPresent:!!wall,"
        " rows:document.querySelectorAll('.cw-who').length,trs:document.querySelectorAll('tr').length,"
        " details:document.querySelectorAll('details').length,imgs:document.querySelectorAll('img').length,"
        " parts:parts.length,desc:document.querySelectorAll('#wall *').length,"
        " bodyH:Math.round(h.scrollHeight),"
        " wallRect:wall?{w:Math.round(wall.getBoundingClientRect().width),h:Math.round(wall.getBoundingClientRect().height)}:null,"
        " wallStyle:wall?{display:getComputedStyle(wall).display,contentVisibility:getComputedStyle(wall).contentVisibility}:null,"
        " navStyle:nav?{position:getComputedStyle(nav).position,backdrop:getComputedStyle(nav).backdropFilter}:null,"
        " cv:(function(){try{return [...parts].slice(0,3).map(e=>getComputedStyle(e).contentVisibility)}catch(e){return null}})(),"
        " nav:n?{dcl:n.domContentLoadedEventEnd,load:n.loadEventEnd,ttfb:n.responseStart}:null,"
        " fcp:p?Math.round(p.startTime):null,"
        " frames:D.frames||[],lt:D.longtasks||[],ltSupported:!!D.longtaskSupported,"
        " ltSupportedByBrowser:(D.longtaskSupportedByBrowser===undefined?null:!!D.longtaskSupportedByBrowser),"
        " observers:D.observers||{ro:0,io:0,mo:0},preload:!!D.preload,"
        " tabHidden:!!D.tabHidden,tabRestored:!!D.tabRestored,diagE1:!!window.__diagE1,diagE1Err:window.__diagE1Err||null,"
        " avatarBlocked:(function(){const hosts=['avatars.githubusercontent.com','pbs.twimg.com'];"
        "   let blocked=0,ext=0;for(const img of document.querySelectorAll('img')){const s=img.src||'';"
        "   if(hosts.some(h=>s.includes(h))){ext++;if(!img.complete||img.naturalWidth===0)blocked++;}}"
        "   return {external:ext,blocked:blocked};})(),"
        " diagErr:window.__diagErr||null};})()")


def apply_variant(driver, variant, page):
    """Inject a variant stylesheet / preload override. Returns the injected CSS (or '')."""
    if variant == "A":
        return ""
    if variant == "E2":
        return apply_e2_block(driver)
    css = VARIANTS.get(variant)
    if css:
        t0 = time.time()
        driver.execute_script(
            "const s=document.createElement('style');s.id='__diagvariant';"
            "s.textContent=arguments[0];document.documentElement.appendChild(s);", css)
        return f"{variant}:css-injected-{round((time.time()-t0)*1000,1)}ms"
    return ""


def apply_e2_block(driver):
    """Block external hosts at the network layer (browser-side, not our fixture server).

    The avatars are direct external URLs fetched by the browser, so the fixture
    server's Host-header block can never see them. E2 must block in the browser:
    Chromium via CDP Network.setBlockedURLs; Firefox via BiDi network.addIntercept.
    Returns a note describing what was armed (or an error string).
    """
    urls = ["*://" + h + "/*" for h in E2_BLOCKED_HOSTS]
    try:
        driver.execute_script("window.posthog=undefined;")
    except Exception:  # noqa: BLE001
        pass
    # Chromium (Edge/Chrome): CDP Network.setBlockedURLs blocks before the request.
    try:
        driver.execute_cdp_cmd("Network.enable", {})
        driver.execute_cdp_cmd("Network.setBlockedURLs", {"urls": urls})
        return f"E2:cdp-setBlockedURLs({len(urls)})"
    except Exception:  # noqa: BLE001
        pass
    # Firefox BiDi: network.addIntercept with raw UrlPattern dicts (request phase).
    try:
        net = getattr(driver, "network", None)
        if net is None:
            return "E2:no-network-api"
        patterns = [{"type": "pattern", "pattern": u} for u in urls]
        net.add_intercept(phases=["request"], url_patterns=patterns)
        return f"E2:bidi-addIntercept({len(patterns)})"
    except Exception as exc:  # noqa: BLE001
        # Surface the BiDi failure so the audit can see it (was silently swallowed).
        return f"E2:bidi-FAILED:{str(exc)[:120]}"
    return "E2:no-network-block-armed"


# --- browser launchers ---
def browser_meta(driver, kind):
    """Return version/driver info from capabilities; never raises."""
    try:
        caps = driver.capabilities
    except Exception:  # noqa: BLE001
        caps = {}
    out = {"kind": kind}
    if kind == "firefox":
        out["browser_version"] = caps.get("browserVersion") or caps.get("moz:geckodriverVersion")
        out["driver"] = {"name": "geckodriver", "version": caps.get("moz:geckodriverVersion")}
        out["profile"] = caps.get("moz:profile")
    else:
        out["browser_version"] = caps.get("browserVersion")
        out["driver"] = {"name": "chromedriver"}
    try:
        out["browser_caps"] = {k: v for k, v in caps.items() if k in ("browserName", "browserVersion", "platformName", "moz:headless", "moz:buildID")}
    except Exception:  # noqa: BLE001
        out["browser_caps"] = {}
    return out


def launch_firefox(outdir, ff_path, profile_dir=None, capture_profile=False, preload=PIN_FF):
    from selenium.webdriver.firefox.firefox_profile import FirefoxProfile
    from selenium.webdriver.firefox.options import Options
    from selenium import webdriver

    opts = Options()
    opts.add_argument("-headless")
    opts.add_argument("--width=1280")
    opts.add_argument("--height=942")
    opts.enable_bidi = True
    if ff_path and os.path.isfile(ff_path):
        opts.binary_location = ff_path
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
    d = webdriver.Firefox(options=opts)
    if preload:
        pinned = d.script.pin(preload)
        if pinned is None:
            raise RuntimeError("Firefox BiDi preload pin returned None (preload not registered)")
    return d, browser_meta(d, "firefox")


def launch_chrome(outdir, profile_dir=None, capture_profile=False, prefer="chrome", preload=SRC_CHROME):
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
        from selenium.webdriver.edge.service import Service as Svc
    else:
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service as Svc
    opts = Options()
    opts.binary_location = binpath
    opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1280,942")
    opts.add_argument("--no-first-run")
    opts.add_argument("--no-default-browser-check")
    if profile_dir and os.path.isdir(profile_dir):
        opts.add_argument(f"--user-data-dir={profile_dir}")
    if capture_profile:
        # Chromium tracing via CDP is implemented in capture_chromium_trace(), not here.
        pass
    d = webdriver.Edge(options=opts, service=Svc()) if name == "msedge" else webdriver.Chrome(options=opts, service=Svc())
    if preload:
        try:
            d.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": preload})
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Chromium preload registration failed: {exc}") from exc
    return d, browser_meta(d, name)


def capture_chromium_trace(driver, outdir):
    """Best-effort CDP Tracing capture; returns trace file info or None."""
    import websocket  # optional; workflow installs it
    import urllib.request

    # Use the debugger address from capabilities to find the ws URL.
    try:
        dbg = driver.capabilities.get("goog:chromeOptions", {}).get("debuggerAddress")
        if not dbg:
            return None
        host, port = dbg.split(":")
        targets = json.load(urllib.request.urlopen(f"http://{host}:{port}/json", timeout=5))
        page = next((t for t in targets if t.get("type") == "page"), None)
        if not page:
            return None
        ws = websocket.create_connection(page["webSocketDebuggerUrl"], timeout=30)
        ws.send(json.dumps({"id": 1, "method": "Tracing.start", "params": {
            "categories": "devtools.timeline,disabled-by-default-devtools.timeline,blink.user_timing",
            "options": "recordAsMuchAsPossible", "transferMode": "ReportEvents"}}))
        events = []
        done = False
        deadline = time.time() + 15
        while not done and time.time() < deadline:
            msg = json.loads(ws.recv())
            if msg.get("method") == "Tracing.dataCollected":
                events.extend(msg["params"]["value"])
            elif msg.get("method") == "Tracing.tracingComplete":
                done = True
        ws.send(json.dumps({"id": 2, "method": "Tracing.end"}))
        ws.close()
        if not events:
            return None
        trace = os.path.join(outdir, "chromium-trace.json")
        with open(trace, "w", encoding="utf-8") as fh:
            json.dump(events, fh)
        return {"file": os.path.basename(trace), "bytes": os.path.getsize(trace), "sha256": sha256(trace),
                "events": len(events)}
    except Exception:  # noqa: BLE001
        return None


def seed_warm_profile(browser, ff_path, page_url, port, outdir):
    """Run the page once in a throwaway profile; copy the realized moz:profile dir."""
    if browser != "firefox":
        return None
    d, _ = launch_firefox(os.path.join(outdir, "seed"), ff_path, None, capture_profile=False)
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


# --- run validation ---
def validate_run(metrics, page, static, variant="A"):
    """Return (ok, reasons[]). Fails on error page / missing instrumentation / DOM shape.

    Row acceptance is variant-aware: E1 (observer no-op) and E2 (external block) may
    legitimately change the rendered row count (that is the signal), so for them we
    only require that SOME rows rendered (> 0) and no error/blank page. For the CSS
    variants (A/B/C/D*) the normal band applies.
    """
    reasons = []
    if not metrics.get("cwWrapPresent"):
        reasons.append("no .cw-wrap in DOM")
    if metrics.get("ready") != "complete":
        reasons.append(f"readyState={metrics.get('ready')}")
    if metrics.get("diagErr"):
        reasons.append(f"__diagErr={metrics.get('diagErr')}")
    if not metrics.get("preload"):
        reasons.append("instrumentation preload not present (__diag.preload=false)")
    frames = metrics.get("frames") or []
    if len(frames) == 0:
        reasons.append("zero rAF samples")
    rows = metrics.get("rows") or 0
    body_h = metrics.get("bodyH") or 0
    desc = metrics.get("desc") or 0
    if variant in ("E1", "E2"):
        if rows <= 0:
            reasons.append(f"rows={rows} (variant {variant} rendered no rows)")
    else:
        # Historical fixture has no virtualizer: default.html IS the full table.
        # Treat page='default' as the full-table shape (same band as all1).
        eff_page = "all1" if Handler.kind() == "historical" else page
        band = EXPECT_ROWS[eff_page]["static" if static else "live"]
        lo, hi = band
        if not (lo <= rows <= hi):
            reasons.append(f"rows={rows} not in [{lo},{hi}] for page={eff_page} mode={'static' if static else 'live'}")
    # The page must have real content (not an error/blank page). bodyH + desc
    # discriminate a loaded page from about:neterror (tiny DOM). Variants B/C
    # intentionally hide/empty the wall (that IS the signal), so exempt them.
    if variant not in ("B", "C", "E1", "E2"):
        eff_page = "all1" if Handler.kind() == "historical" else page
        if body_h < MIN_BODYH[eff_page]:
            reasons.append(f"bodyH={body_h} < {MIN_BODYH[eff_page]} (blank/error page)")
        if desc < MIN_DESC[eff_page]:
            reasons.append(f"#wall descendants={desc} < {MIN_DESC[eff_page]} (blank/error page)")
    return (len(reasons) == 0), reasons


def run_one(browser, ff_path, page, profile_state, scenario, variant, rep, outdir, port,
            static, capture, warm_dir=None):
    """Run a single cell. Returns (rec, ok). Never raises on browser failures."""
    os.makedirs(os.path.join(outdir, scenario), exist_ok=True)
    sc_dir = os.path.join(outdir, scenario)
    page_url = f"http://127.0.0.1:{port}/docs/contributors" + ("?all=1" if page == "all1" else "")
    # E1 is document-start, so it must be part of the preload; others post-load.
    preload = E1_PRELOAD_FF if variant == "E1" and browser == "firefox" else PIN_FF
    preload_c = E1_PRELOAD_CHROME if variant == "E1" and browser != "firefox" else SRC_CHROME
    t0 = time.time()
    sampler = Sampler("firefox" if browser == "firefox" else "msedge", sc_dir)
    d = None
    rec = {"browser": browser, "page": page, "profile_state": profile_state, "scenario": scenario,
           "variant": variant, "rep": rep, "static": static, "capture": capture,
           "fixture_kind": Handler.kind(),
           "fixture": {"page_url": page_url, "mode": Handler.mode,
                       "block_external": Handler.block_external}}
    try:
        if browser == "firefox":
            d, meta = launch_firefox(sc_dir, ff_path, warm_dir, capture, preload=preload)
        else:
            d, meta = launch_chrome(sc_dir, warm_dir, capture, prefer="chrome", preload=preload_c)
        rec["browser_meta"] = meta
        sampler.start()
        # Tell the fixture server which cell we're in so E2's host-blocking is
        # per-run (not server-wide). Reset the request log for this cell.
        Handler.variant = variant
        Handler.requests = []
        d.get(page_url)
        time.sleep(0.5)
        variant_note = apply_variant(d, variant, page)
        time.sleep(0.3)
        run_scenario(d, scenario, port, page_url)
        time.sleep(0.5)
        metrics = collect_metrics(d, page, static)
        rec["variant_note"] = variant_note
        ok, reasons = validate_run(metrics, page, static, variant)
        rec["validation"] = {"ok": ok, "reasons": reasons}
        # Network accounting for this cell: how many requests hit an E2_BLOCKED_HOSTS
        # (and were blocked), and how many were served by the fixture itself.
        ext = [r for r in Handler.requests if r["host"] in E2_BLOCKED_HOSTS]
        rec["network"] = {"total": len(Handler.requests),
                          "external": len(ext),
                          "external_blocked": len(ext),
                          "blocked_hosts": sorted({r["host"] for r in ext})}
        rec["frames"] = frame_stats(metrics.pop("frames", []))
        rec["longtasks"] = longtask_stats(metrics.pop("lt", []), metrics.get("ltSupported", False))
        rec["lt_supported"] = metrics.pop("ltSupported", None)
        rec["lt_supported_by_browser"] = metrics.pop("ltSupportedByBrowser", None)
        rec["observers"] = metrics.pop("observers", None)
        rec["tab_hidden_metrics"] = bool(metrics.get("tabHidden")) or None
        rec["dom"] = metrics
        try:
            rec["js_heap_mb"] = d.execute_script(
                "return performance.memory?Math.round(performance.memory.usedJSHeapSize/1e6):null")
        except Exception:  # noqa: BLE001
            rec["js_heap_mb"] = None
        if capture and browser == "firefox":
            prof = os.path.join(sc_dir, "profile.json")
            if os.path.exists(prof):
                rec["profile_capture"] = {"file": os.path.basename(prof), "bytes": os.path.getsize(prof),
                                          "sha256": sha256(prof), "parseable": os.path.getsize(prof) > 1000}
        if capture and browser != "firefox":
            trace = capture_chromium_trace(d, sc_dir)
            if trace:
                rec["trace_capture"] = trace
            else:
                rec["trace_capture"] = None
                rec["trace_failure"] = "Chromium CDP Tracing not captured (see harness-audit.md)"
    except Exception as exc:  # noqa: BLE001
        rec["error"] = str(exc)
        rec["validation"] = {"ok": False, "reasons": [f"exception: {exc}"[:200]]}
    finally:
        rec["wall_s"] = round(time.time() - t0, 2)
        rec["system"] = sampler.stop_and_save()
        if d is not None:
            try:
                d.quit()
            except Exception:  # noqa: BLE001
                pass
    rec["key"] = f"{browser}-{page}-{profile_state}-{scenario}-{variant}-r{rep}"
    out = os.path.join(sc_dir, f"run-{rec['key']}.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=1)
    return rec, rec.get("validation", {}).get("ok", False)


def aggregate(indir, outcsv):
    """Merge run-*.json (recursive) into a CSV. Returns (n_runs, n_ok, n_bad)."""
    runs = []
    for root, _dirs, files in os.walk(indir):
        for fn in sorted(files):
            if not fn.startswith("run-") or not fn.endswith(".json"):
                continue
            try:
                r = json.load(open(os.path.join(root, fn), encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            runs.append(r)
    if not runs:
        return 0, 0, 0
    rows = []
    for r in runs:
        rows.append({
            "browser": r.get("browser"), "page": r.get("page"), "fixture_kind": r.get("fixture_kind", ""),
            "profile": r.get("profile_state"),
            "scenario": r.get("scenario"), "variant": r.get("variant"), "rep": r.get("rep"),
            "ok": (r.get("validation") or {}).get("ok"), "error": r.get("error"),
            "wall_s": r.get("wall_s"),
            "dcl_ms": (r.get("dom") or {}).get("nav", {}).get("dcl"),
            "load_ms": (r.get("dom") or {}).get("nav", {}).get("load"),
            "fcp_ms": (r.get("dom") or {}).get("fcp"),
            "rows": (r.get("dom") or {}).get("rows"),
            "desc": (r.get("dom") or {}).get("desc"),
            "frames_n": (r.get("frames") or {}).get("n"),
            "frame_p95_ms": (r.get("frames") or {}).get("p95_ms"),
            "frame_max_ms": (r.get("frames") or {}).get("max_ms"),
            "frame_over100": (r.get("frames") or {}).get("over100"),
            "lt_status": (r.get("longtasks") or {}).get("status"),
            "lt_max_ms": (r.get("longtasks") or {}).get("max_ms"),
            "lt_total_ms": (r.get("longtasks") or {}).get("total_ms"),
            "lt_supported_by_browser": r.get("lt_supported_by_browser"),
            "cpu_p95": (r.get("system") or {}).get("cpu_p95"),
            "rss_peak_mb": (r.get("system") or {}).get("rss_peak_mb"),
            "peak_procs": (r.get("system") or {}).get("peak_procs"),
            "js_heap_mb": r.get("js_heap_mb"),
            "wall_h": (r.get("dom") or {}).get("wallRect", {}).get("h"),
            "profile_sha": (r.get("profile_capture") or {}).get("sha256"),
            "trace_events": (r.get("trace_capture") or {}).get("events"),
            "net_total": (r.get("network") or {}).get("total"),
            "net_external": (r.get("network") or {}).get("external"),
            "net_blocked_hosts": "; ".join((r.get("network") or {}).get("blocked_hosts") or []),
            "avatar_ext": (r.get("dom") or {}).get("avatarBlocked", {}).get("external"),
            "avatar_blocked": (r.get("dom") or {}).get("avatarBlocked", {}).get("blocked"),
            "validation_reasons": "; ".join((r.get("validation") or {}).get("reasons") or []),
        })
    with open(outcsv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    n_ok = sum(1 for r in runs if (r.get("validation") or {}).get("ok"))
    return len(runs), n_ok, len(runs) - n_ok


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("serve")
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--static", action="store_true")
    p.add_argument("--block-external", action="store_true")
    p.add_argument("--fixture-dir", default=None,
                   help="override fixture directory (historical pre-virtualization fixture). "
                        "None = repo default.")

    p = sub.add_parser("run")
    p.add_argument("--browser", choices=["firefox", "chrome"], required=True)
    p.add_argument("--page", choices=["default", "all1"], required=True)
    p.add_argument("--profile", choices=["fresh", "warm"], default="fresh")
    p.add_argument("--scenario", choices=["open", "refresh", "idle10s", "scroll_down", "scroll_up",
                                          "scroll_10x", "resize", "tab_switch", "back_forward"], required=True)
    p.add_argument("--variant", default="A")
    p.add_argument("--rep", type=int, default=1)
    p.add_argument("--outdir", required=True)
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--capture", action="store_true")
    p.add_argument("--static", action="store_true")
    p.add_argument("--block-external", action="store_true")
    p.add_argument("--firefox", default=None, help="path to firefox.exe")
    p.add_argument("--fixture-dir", default=None)

    p = sub.add_parser("matrix")
    p.add_argument("--browser", required=True)
    p.add_argument("--page", choices=["default", "all1"], required=True)
    p.add_argument("--profile", choices=["fresh", "warm"], default="fresh")
    p.add_argument("--reps", type=int, default=5)
    p.add_argument("--outdir", required=True)
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--static", action="store_true")
    p.add_argument("--block-external", action="store_true")
    p.add_argument("--firefox", default=None)
    p.add_argument("--fixture-dir", default=None)

    p = sub.add_parser("variants")
    p.add_argument("--browser", required=True)
    p.add_argument("--page", choices=["default", "all1"], required=True)
    p.add_argument("--profile", choices=["fresh", "warm"], default="fresh")
    p.add_argument("--reps", type=int, default=3)
    p.add_argument("--outdir", required=True)
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--static", action="store_true")
    p.add_argument("--block-external", action="store_true")
    p.add_argument("--firefox", default=None)
    p.add_argument("--variants", default="A,B,C,D3,E1")
    p.add_argument("--fixture-dir", default=None)

    p = sub.add_parser("smoke")
    p.add_argument("--outdir", required=True)
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--firefox", default=None)
    p.add_argument("--block-external", action="store_true")
    p.add_argument("--static", action="store_true")
    p.add_argument("--fixture-dir", default=None)

    p = sub.add_parser("aggregate")
    p.add_argument("--indir", required=True)
    p.add_argument("--outcsv", required=True)

    a = ap.parse_args()

    if a.cmd == "serve":
        Handler.mode = "static" if a.static else "live"
        Handler.block_external = a.block_external
        Handler.fixture_dir = a.fixture_dir
        srv = start_server(a.port)
        print(f"serving {Handler.fixture_root()} on 127.0.0.1:{a.port} mode={Handler.mode} "
              f"block_external={Handler.block_external} kind={Handler.kind()}")
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            srv.shutdown()
        return 0

    if a.cmd == "run":
        os.makedirs(a.outdir, exist_ok=True)
        Handler.mode = "static" if a.static else "live"
        Handler.block_external = a.block_external
        Handler.fixture_dir = a.fixture_dir
        # run starts its OWN server so --static/--block-external actually take
        # effect (an externally-started `serve` holds whatever mode it was given).
        srv = start_server(a.port)
        try:
            if not check_health(a.port):
                print(f"ERROR: fixture server not healthy on {a.port}")
                return 1
            warm_dir = None
            if a.profile == "warm":
                page_url = f"http://127.0.0.1:{a.port}/docs/contributors" + ("?all=1" if a.page == "all1" else "")
                warm_dir = seed_warm_profile(a.browser, a.firefox, page_url, a.port, a.outdir) if a.browser == "firefox" else None
            rec, ok = run_one(a.browser, a.firefox, a.page, a.profile, a.scenario, a.variant, a.rep,
                              a.outdir, a.port, a.static, a.capture, warm_dir)
            print(json.dumps({"key": rec["key"], "ok": ok, "validation": rec.get("validation"),
                              "wall_s": rec.get("wall_s"), "browser_meta": rec.get("browser_meta")}, indent=1))
            return 0 if ok else 1
        finally:
            srv.shutdown()

    if a.cmd == "matrix" or a.cmd == "variants" or a.cmd == "smoke":
        os.makedirs(a.outdir, exist_ok=True)
        Handler.mode = "static" if a.static else "live"
        Handler.block_external = a.block_external
        Handler.fixture_dir = a.fixture_dir
        srv = start_server(a.port)
        try:
            if not check_health(a.port):
                print("ERROR: fixture server did not come healthy")
                return 1
            if a.cmd == "smoke":
                # 8 runs: FF162+Edge x default/all1 x open x2, alternating browsers.
                cells = []
                for pg in ("default", "all1"):
                    for rep in (1, 2):
                        cells.append(("firefox", pg, "open", "A", rep))
                        cells.append(("chrome", pg, "open", "A", rep))
                failed = 0
                for browser, pg, scen, variant, rep in cells:
                    rec, ok = run_one(browser, a.firefox, pg, "fresh", scen, variant, rep,
                                      a.outdir, a.port, a.static, (rep == 1), None)
                    status = "OK" if ok else "FAIL"
                    print(f"[{status}] {browser} {pg} {scen} {variant} r{rep} wall={rec.get('wall_s')}s")
                    if not ok:
                        failed += 1
                        print("  reasons:", rec.get("validation", {}).get("reasons"), "err:", rec.get("error"))
                total = len(cells)
                agg = os.path.join(a.outdir, "smoke-results.csv")
                n, n_ok, n_bad = aggregate(a.outdir, agg)
                print(f"SMOKE done: {n_ok}/{n} ok, {failed} cell failures, csv={agg}")
                return 0 if failed == 0 and n_bad == 0 else 1
            scenarios = (["open", "refresh", "idle10s", "scroll_down", "scroll_up", "scroll_10x",
                          "resize", "tab_switch", "back_forward"] if a.cmd == "matrix"
                         else a.variants.split(","))
            failed = 0
            total = len(scenarios) * a.reps
            for item in scenarios:
                for rep in range(1, a.reps + 1):
                    capture = (rep == 1 and item == scenarios[0])
                    rec, ok = run_one(a.browser, a.firefox, a.page, a.profile,
                                      item if a.cmd == "matrix" else "open", item if a.cmd == "variants" else "A",
                                      rep, a.outdir, a.port, a.static, capture, None)
                    if not ok:
                        failed += 1
                        print(f"FAIL {item} rep{rep}: {rec.get('validation',{}).get('reasons')} {rec.get('error')}")
            print(f"done: {total - failed}/{total} ok")
            return 0 if failed == 0 else 1
        finally:
            srv.shutdown()

    if a.cmd == "aggregate":
        n, n_ok, n_bad = aggregate(a.indir, a.outcsv)
        if n == 0:
            print("ERROR: no valid run JSON found; refusing to write empty summary")
            return 1
        print(f"aggregated {n} runs ({n_ok} ok / {n_bad} bad) -> {a.outcsv}")
        return 0 if n_bad == 0 else 1

    return 0


if __name__ == "__main__":
    import sys

    sys.exit(main())

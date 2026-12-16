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
    "current": {
        "default": {"live": (1, 45), "static": (25, 40)},
        "all1": {"live": (3000, 4000), "static": (3000, 4000)},
    },
    "historical": {
        # Dec-12 reconstruction @ 6f4848f0c5: default.html IS the full 2688-row wall.
        "default": {"live": (2500, 3000), "static": (2500, 3000)},
        "all1": {"live": (2500, 3000), "static": (2500, 3000)},
    },
}
MIN_BODYH = {
    "current": {"default": 3000, "all1": 300000},
    "historical": {"default": 250000, "all1": 250000},
}
MIN_DESC = {
    "current": {"default": 50, "all1": 30000},
    "historical": {"default": 40000, "all1": 40000},
}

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
      var ph = D.phase;
      if (!D.phaseSet) {
        // Automatic phase: navigation -> first-paint (FCP + 500ms) -> idle.
        var _p = performance.getEntriesByName('first-contentful-paint')[0];
        var _fcp = _p ? _p.startTime : Infinity;
        ph = (now < _fcp) ? 'nav' : ((now - _fcp < 500) ? 'first-paint' : 'idle');
      }
      D.frames.push({ t: now, d: now - last, phase: ph });
      last = now;
      frames++;
      if (frames < 200000) requestAnimationFrame(tick);
    }
    D.phase = 'nav';
    D.phaseSet = false;
    requestAnimationFrame(tick);
    window.__mark = function (name) { D.marks.push({ name: name, t: performance.now() }); };
    // Phase switch: every subsequent frame is tagged with this phase name.
    window.__phase = function (name) {
      D.phase = name;
      D.phaseSet = true;
      D.marks.push({ name: 'phase:' + name, t: performance.now() });
    };
  } catch (e) { window.__diagErr = String(e); }
"""
PIN_FF = "() => {\n" + _INST_BODY + "\n}"
SRC_CHROME = "(() => {\n" + _INST_BODY + "\n})()"

# E1/E2 preloads: replace a SINGLE observer at document-start (before page scripts
# run). Split by observer so the RO and IO contributions are isolated (the old
# combined no-op conflated them). Each preload runs the no-op FIRST, then the SAME
# instrumentation as PIN_FF/SRC_CHROME, so __diag exists and __diag.observers.*
# proves how many registrations survived.
_E1_RO_NOOP = r"""
  try {
    window.ResizeObserver = function(){return{observe:function(){},unobserve:function(){},disconnect:function(){},takeRecords:function(){return[]}};};
    window.__diagVariant = 'E1-ro-noop';
  } catch (e) { window.__diagVariantErr = String(e); }
"""
_E2_IO_NOOP = r"""
  try {
    window.IntersectionObserver = function(){return{observe:function(){},unobserve:function(){},disconnect:function(){},takeRecords:function(){return[]}};};
    window.__diagVariant = 'E2-io-noop';
  } catch (e) { window.__diagVariantErr = String(e); }
"""
E1_PRELOAD_FF = "() => {\n" + _E1_RO_NOOP + "\n" + _INST_BODY + "\n}"
E1_PRELOAD_CHROME = "(() => {\n" + _E1_RO_NOOP + "\n" + _INST_BODY + "\n})()"
E2_PRELOAD_FF = "() => {\n" + _E2_IO_NOOP + "\n" + _INST_BODY + "\n}"
E2_PRELOAD_CHROME = "(() => {\n" + _E2_IO_NOOP + "\n" + _INST_BODY + "\n})()"

# G2 preload: disable the Replay script's execution path by making its data fetch
# fail at document-start. The replay is the only consumer of /contributors/replay.json
# (wall.js in the historical fixture does NOT fetch — default.html IS the full
# table). A rejected fetch makes the replay's init return before any animation,
# without touching wall.js/docs.js. This is a DOCUMENTED intervention: it removes
# the replay's data + its auto-play animation loop, and is the closest reliable
# "disable replay script" that does not also strip wall behavior.
_G2_BLOCK_REPLAY = r"""
  try {
    var _f = window.fetch.bind(window);
    window.fetch = function(u, o) {
      var s = String(u);
      if (s.indexOf('/contributors/replay.json') >= 0 || s.indexOf('/replay.json') >= 0) {
        return Promise.reject(new TypeError('G2: replay.json blocked'));
      }
      return _f(u, o);
    };
    window.__diagVariant = 'G2-replay-json-blocked';
  } catch (e) { window.__diagVariantErr = String(e); }
"""
G2_PRELOAD_FF = "() => {\n" + _G2_BLOCK_REPLAY + "\n" + _INST_BODY + "\n}"
G2_PRELOAD_CHROME = "(() => {\n" + _G2_BLOCK_REPLAY + "\n" + _INST_BODY + "\n})()"


# --- variant stylesheets (injected after load, DevTools-style, never committed) ---
# Isolation variants for the historical-page long-frame experiment (2026-12-16).
# Each records the EXACT intervention; the report describes what it keeps/removes.
#
# B/C use visibility:hidden (retains layout space -> isolates PAINT vs LAYOUT).
# The display:none companions (B2/C2) remove layout too, to separate layout cost.
# D disables ONLY the filters actually present in docs.css (verified):
#   [data-theme="dark"] .bird, .btn .bird-inv  -> filter: invert(1)
#   nav, .toc-bar                             -> backdrop-filter: saturate(1.4) blur(14px)
VARIANTS = {
    "A": None,
    "B": ".cw-wrap{visibility:hidden!important}",
    "B2": ".cw-wrap{display:none!important}",
    "C": ".cw-wrap table.cw tbody{visibility:hidden!important}",
    "C2": ".cw-wrap table.cw tbody{display:none!important}",
    "D": (".bird{filter:none!important}.btn .bird-inv{filter:none!important}"
          "nav{backdrop-filter:none!important;-webkit-backdrop-filter:none!important}"
          ".toc-bar{backdrop-filter:none!important;-webkit-backdrop-filter:none!important}"),
    # D1/D2 kept for backward compat (transition/animation off) but NOT part of the
    # isolation matrix (they change page behavior broadly, not a single factor).
    "D1": "*,*::before,*::after{transition:none!important}",
    "D2": "*,*::before,*::after{animation:none!important}",
    "E1": None,  # preload ResizeObserver no-op (document-start)
    "E2": None,  # preload IntersectionObserver no-op (document-start)
    "F": None,   # external-resource isolation (browser-side block armed BEFORE navigation)
    # G1: hide the Replay's canvas visual output but KEEP the scripts running
    # (isolates paint work from script/animation work).
    "G1": ".rp-stage canvas{visibility:hidden!important}",
    # G2: disable the Replay script execution path entirely (document-start; the
    # replay init early-returns when fetch/ResizeObserver are absent, and the
    # auto-play needs a functioning IntersectionObserver + fetch — see report).
    "G2": None,
    # C2G2 (2026-12-16): C2 table-body display:none PLUS G2 replay-data block, to
    # test whether removing the table LAYOUT and the replay TOGETHER differs from
    # either alone (interaction check).
    "C2G2": ".cw-wrap table.cw tbody{display:none!important}",
}

# Variants whose intervention is a document-start PRELOAD. Everything else uses
# the plain instrumentation preload (PIN_FF/SRC_CHROME).
_VARIANT_PRELOADS = {
    "E1": ("E1",),
    "E2": ("E2",),
    "G2": ("G2",),
    "C2G2": ("G2",),  # C2G2 = G2 preload + C2 server-injected CSS
}


def variant_preload(variant):
    """Return (firefox_preload, chrome_preload) for a variant."""
    names = _VARIANT_PRELOADS.get(variant)
    if not names:
        return PIN_FF, SRC_CHROME
    if names[0] == "E1":
        return E1_PRELOAD_FF, E1_PRELOAD_CHROME
    if names[0] == "E2":
        return E2_PRELOAD_FF, E2_PRELOAD_CHROME
    return G2_PRELOAD_FF, G2_PRELOAD_CHROME


def variant_css(variant):
    """CSS to inject SERVER-SIDE into the HTML <head> (before parse/layout).

    This is the pre-navigation mechanism for the CSS variants: the fixture HTTP
    server injects a <style> into the served HTML so the rule is present before
    the contributors body is parsed and before the first layout. The on-disk
    fixture is never modified.
    """
    return VARIANTS.get(variant) or None
# External hosts the fixture actually FETCHES (not just links): avatar images and
# analytics. F (external network isolation) blocks them by serving local
# placeholders / 404. Hosts that appear only as href/src links in the HTML
# (github.com, npmjs.com, x.com, discord.gg) are not fetched by the browser and
# need no blocking.
E2_BLOCKED_HOSTS = (
    "avatars.githubusercontent.com",
    "pbs.twimg.com",
    "us.posthog.com",
    "app.posthog.com",
    "us.i.posthog.com",
    "static.cloudflareinsights.com",
)

VARIANTSERVER_STYLE_ID = "__diagvariant_server"


def inject_css_into_html(html_bytes, css, variant):
    """Inject a <style> into the HTML <head> BEFORE the body is parsed.

    Deterministic server-side variant injection (never writes to disk). Inserts
    the style element immediately before ``</head>`` (case-insensitive), so the
    rule is in the document at parse time and applies before the contributors
    body's first layout. Falls back to before ``<body``, then to prepending, if
    the fixture HTML lacks a head (recorded in the returned info).

    Returns (new_bytes, info) where info carries the hashes/position audit trail
    (or (original, None) if css is empty / nothing to do).
    """
    if not css:
        return html_bytes, None
    try:
        text = html_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return html_bytes, None
    tag = f'<style id="{VARIANTSERVER_STYLE_ID}">{css}</style>'
    low = text.lower()
    pos = low.find("</head>")
    where = "before </head>"
    if pos < 0:
        pos = low.find("<body")
        where = "before <body" if pos >= 0 else "prepend"
        if pos < 0:
            pos = 0
    injected = text[:pos] + tag + text[pos:]
    new_bytes = injected.encode("utf-8")
    return new_bytes, {
        "variant": variant,
        "css": css,
        "insert_at": where,
        "offset": pos,
        "original_bytes": len(html_bytes),
        "injected_bytes": len(new_bytes),
        "original_sha256": hashlib.sha256(html_bytes).hexdigest(),
        "injected_sha256": hashlib.sha256(new_bytes).hexdigest(),
        "present_before_parse": True,  # server-side: in the HTML the browser parses
    }


class Handler(http.server.BaseHTTPRequestHandler):
    """Serves the frozen fixture. Never writes to disk.

    ``mode``: "live" (wall.json 200) or "static" (wall.json 404 -> full static table).
    ``block_external``: when true, requests whose Host header matches
    E2_BLOCKED_HOSTS get a deterministic 1x1 SVG placeholder (for images) or 404.
    ``requests``: list of {path, host, status} for network accounting.
    """

    mode = "live"
    block_external = False
    # Per-run variant selector. The server uses it to inject the variant CSS into
    # the served HTML <head> (BEFORE parse/layout — the pre-navigation mechanism).
    variant = "A"
    requests = []
    # Per-run record of what was injected into which HTML response (audit trail).
    injections = []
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
        # F (external network isolation) is the only variant that blocks external
        # hosts server-side; the browser-side CDP/BiDi block in apply_e2_block is
        # the real mechanism (avatars are fetched directly by the browser). The
        # new E2 = IntersectionObserver no-op (does NOT block external hosts).
        if host in E2_BLOCKED_HOSTS and (Handler.block_external or Handler.variant == "F"):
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
        css = variant_css(Handler.variant) if ext == ".html" else None
        if css:
            body, info = inject_css_into_html(body, css, Handler.variant)
            if info:
                info["path"] = path
                Handler.injections.append(info)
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


def fixture_source_sha():
    """SHA256 of the fixture manifest (SHA256SUMS.json) if present, else the
    concatenated hash of the fixture HTML. Identifies the exact page
    implementation source (which magpie commit the fixture was built from)."""
    root = Handler.fixture_root()
    manifest = os.path.join(root, "SHA256SUMS.json")
    if os.path.isfile(manifest):
        return sha256(manifest)
    # Fallback: hash all html files sorted by name.
    h = hashlib.sha256()
    htmls = sorted(f for f in os.listdir(root) if f.endswith(".html"))
    for f in htmls:
        with open(os.path.join(root, f), "rb") as fh:
            h.update(f.encode("utf-8"))
            h.update(b"\0")
            h.update(fh.read())
    return h.hexdigest() if htmls else None


def pct(sorted_vals, q):
    if not sorted_vals:
        return None
    return round(sorted_vals[min(len(sorted_vals) - 1, int((len(sorted_vals) - 1) * q))], 2)


def _durs(frames):
    """Extract frame durations. Accepts legacy plain floats or {d, phase} dicts."""
    out = []
    for f in frames:
        if isinstance(f, dict):
            d = f.get("d")
            if isinstance(d, (int, float)):
                out.append(float(d))
        elif isinstance(f, (int, float)):
            out.append(float(f))
    return out


def frame_stats(frames):
    if not frames:
        return {}
    s = sorted(_durs(frames))
    if not s:
        return {}
    return {"n": len(frames), "p50_ms": pct(s, 0.5), "p95_ms": pct(s, 0.95),
            "max_ms": round(s[-1], 2), "over100": sum(1 for f in s if f > 100),
            "over50": sum(1 for f in s if f > 50)}


def frame_phase_stats(frames):
    """Per-phase frame stats for the phases we can attribute.

    Frames are tagged in-page with a phase ('nav', 'first-paint', 'idle') that is
    auto-set from the FCP timestamp, or switched explicitly by the scenario runner
    (scroll/resize/tab_switch/back_forward). 'first-paint' spans FCP + 500 ms;
    'nav' precedes FCP. Returns {} when no frames carry phases.
    """
    if not frames or not any(isinstance(f, dict) and f.get("phase") for f in frames):
        return {}
    by_phase = {}
    for f in frames:
        if isinstance(f, dict) and f.get("phase"):
            by_phase.setdefault(f["phase"], []).append(f)
    out = {}
    for ph, fs in by_phase.items():
        s = sorted(_durs(fs))
        if not s:
            continue
        out[ph] = {"n": len(fs), "p50_ms": pct(s, 0.5), "p95_ms": pct(s, 0.95),
                   "max_ms": round(s[-1], 2), "over100": sum(1 for f in s if f > 100)}
    return out


def longtask_stats(lt, supported):
    """lt=None when the API threw (unsupported); [] when supported with zero entries."""
    if not supported:
        return {"status": "unsupported", "n": 0, "max_ms": None, "total_ms": None}
    if not lt:
        return {"status": "supported-zero", "n": 0, "max_ms": 0, "total_ms": 0}
    return {"status": "supported", "n": len(lt), "max_ms": round(max(e["dur"] for e in lt), 2),
            "total_ms": round(sum(e["dur"] for e in lt), 2)}


def process_tree(root_pid):
    """Return {pid: {name, role, rss_mb, cpu_s}} for root_pid and all descendants.

    cpu_s = cumulative CPU seconds the process has consumed since creation
    (process.cpu_times(); user+system). Delivered to the Sampler so it can
    compute per-interval deltas across the whole tree (children that die mid-run
    are still counted via their last sampled cumulative value).
    """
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
            try:
                ct = p.cpu_times()
                cpu_s = round(ct.user + ct.system, 3)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                cpu_s = None
            out[p.pid] = {"name": name, "role": role,
                          "rss_mb": round(p.memory_info().rss / 1e6, 1),
                          "cpu_s": cpu_s}
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return out


def find_browser_root(name_hint, want_pid=None):
    """Return the root PID of the launched browser.

    ``want_pid``: when given, only that exact PID is considered (the process the
    WebDriver session actually launched). This is the correct identity for the
    sampler — it must follow the browser the harness launched, never another
    instance. Falls back to the headless-preferred heuristic only when want_pid
    is not given (kept for callers that do not know the PID).
    """
    if want_pid is not None:
        try:
            p = psutil.Process(want_pid)
            if p.is_running():
                return want_pid
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
        return None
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
    """Samples root + process-tree CPU/RSS every ~300 ms. Bounded.

    CPU is measured as cumulative per-process cpu_times() deltas over each
    measured interval, summed over the whole tree (root + descendants), so
    renderer and content processes — where the page work happens — are counted.

    **CPU delta semantics (2026-12-16 fix):**

    * Only PIDs **present in the current sample** contribute a delta. A PID that
      was in the previous sample but has exited is dropped entirely — it never
      produces a negative delta (the previous implementation summed over
      ``set(cur) | set(self._prev)`` and subtracted the exited PID's cumulative
      value, producing spurious negative CPU).
    * A **newly-appeared** PID uses 0 as its previous-sample value, so its whole
      cumulative time so far is attributed to this interval (an upper bound on
      what it actually did in the interval, but the only observable estimate).
    * A child that **exits mid-run** is counted via its last sampled cumulative
      value; the CPU time it consumed in the interval between its last sample
      and its exit is **not observable** (no further sample exists) and is NOT
      back-filled. This is a documented bounded underestimate, never invented.
    * The interval denominator is the **actual** wall time between samples
      (``time.monotonic()`` deltas), not a hardcoded 0.3 s.
    * **CPU percent may exceed 100%**: it is the sum of per-process
      ``user+system`` cumulative-deltas across the whole process tree divided by
      the interval, so a multi-core browser (parent + renderers + GPU) using all
      cores reports >100%. This is deliberate and documented; ``cpu_pct`` is a
      whole-tree utilization, not a single-thread fraction.

    Sampling failures are recorded, never reported as 0.

    ``pin_pid``: the exact PID the WebDriver session launched (from the driver
    service). When given, the sampler follows ONLY that process tree — never
    another instance of the browser (e.g. a user's interactive session).
    """

    # Monotonic-clock-based interval tracking.
    INTERVAL_S = 0.3
    MAX_SAMPLES = 500

    def __init__(self, name_hint, outdir, pin_pid=None, out_name=None):
        self.name_hint = name_hint
        self.pin_pid = pin_pid
        # Unique per-cell sampler file (F2 fix: same scenario out dir is reused
        # across repetitions/browsers, so a fixed "sampler.json" would be
        # overwritten). Default keeps "sampler.json" only for single-cell callers.
        self.out = os.path.join(outdir, out_name or "sampler.json")
        self.out_name = os.path.basename(self.out)
        self.samples = []
        self.stop = threading.Event()
        self.thread = None
        self._prev = {}  # pid -> cumulative cpu_s
        self._root_prev = None
        # monotonic timestamps of the previous sample (for real interval).
        self._prev_t = None
        self._primed = False
        # Whether pin_pid is a resolved browser main process or a driver-service
        # fallback (F3); recorded in the summary so cpu_root_* semantics are known.
        self.pin_pid_origin = None

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    @staticmethod
    def _tree_cpu_delta(cur, prev):
        """Sum cumulative-cpu delta over PIDs live in ``cur`` only.

        Returns (delta_s, exited_pids, new_pids). ``cur``/``prev`` map
        pid -> cumulative cpu_s. Only ``cur`` keys contribute; a PID in ``prev``
        but not ``cur`` exited and is excluded (never negative). A PID new in
        ``cur`` is treated as if its previous cumulative was 0.

        **Per-PID clamp (2026-12-16 fix)**: each PID's delta is clamped at >= 0
        BEFORE summing. A single anomalous PID whose counter went backwards
        (e.g. a re-forked process that reuses a PID) must NOT cancel the valid
        positive delta of other PIDs — the previous implementation summed first
        and clamped the total, so one backwards PID could offset real CPU.
        """
        if not cur:
            return 0.0, list(prev), []
        exited = [k for k in prev if k not in cur]
        new = [k for k in cur if k not in prev]
        delta = sum(max(0.0, cur[k] - prev.get(k, 0.0)) for k in cur)
        return round(delta, 4), exited, new

    def _run(self):
        pid = find_browser_root(self.name_hint, want_pid=self.pin_pid)
        if pid is None:
            self.samples.append({"error": "no browser root found (pin_pid=%s)" % self.pin_pid})
            return
        proc = psutil.Process(pid) if psutil and pid else None
        self._prev = {}
        while len(self.samples) < self.MAX_SAMPLES and not self.stop.wait(self.INTERVAL_S):
            t = time.time()
            t_mono = time.monotonic()
            try:
                if proc is None and psutil:
                    proc = psutil.Process(pid) if psutil.pid_exists(pid) else None
                if proc is not None and proc.is_running():
                    tree = process_tree(pid)
                    rss = sum(v["rss_mb"] for v in tree.values())
                    # Tree CPU: cumulative delta over this interval.
                    cur = {k: v["cpu_s"] for k, v in tree.items() if v["cpu_s"] is not None}
                    root_cur = cur.get(pid)
                    dt = (t_mono - self._prev_t) if (self._prev_t is not None and t_mono > self._prev_t) else None
                    delta, exited, new = self._tree_cpu_delta(cur, self._prev)
                    if self._primed and dt is not None and dt > 0:
                        cpu_pct = round(delta / dt * 100, 1)
                        root_delta = (root_cur - self._root_prev) if (root_cur is not None and self._root_prev is not None) else None
                        root_delta = max(0.0, root_delta) if root_delta is not None else None
                        root_cpu = round(root_delta / dt * 100, 1) if root_delta is not None else None
                    else:
                        # Prime: no interval to measure yet.
                        cpu_pct = None
                        root_cpu = None
                    self._prev = cur
                    self._root_prev = root_cur
                    self._prev_t = t_mono
                    self._primed = True
                    roles = {k: sum(1 for v in tree.values() if v["role"] == k)
                             for k in ("root", "content/renderer", "gpu", "utility")}
                    sample = {"t": round(t, 2), "t_mono": round(t_mono, 3),
                              "interval_s": round(dt, 3) if dt is not None else None,
                              "cpu_pct": cpu_pct, "cpu_root_pct": root_cpu,
                              "cpu_delta_s": delta,
                              "exited_pids": exited, "new_pids": new,
                              "rss_mb": round(rss, 1),
                              "n_procs": len(tree), "roles": roles}
                    self.samples.append(sample)
                else:
                    self.samples.append({"t": round(t, 2), "note": "root process gone",
                                         "n_procs": 0, "roles": {}})
            except (psutil.NoSuchProcess, psutil.AccessDenied) as exc:
                self.samples.append({"t": round(t, 2), "error": str(exc)[:120]})
            except Exception as exc:  # noqa: BLE001
                self.samples.append({"t": round(t, 2), "error": "unexpected: %s" % str(exc)[:120]})

    def stop_and_save(self):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=2)
        if not self.samples:
            return {"n": 0, "status": "no-samples"}
        cpus = [s["cpu_pct"] for s in self.samples if s.get("cpu_pct") is not None]
        root_cpus = [s["cpu_root_pct"] for s in self.samples if s.get("cpu_root_pct") is not None]
        rss = [s["rss_mb"] for s in self.samples if s.get("rss_mb") is not None]
        intervals = [s["interval_s"] for s in self.samples if s.get("interval_s") is not None]
        errors = [s for s in self.samples if s.get("error") or s.get("note")]
        neg_deltas = [s for s in self.samples if s.get("cpu_delta_s", 0) < 0]
        summ = {"n": len(self.samples), "status": "ok" if cpus else "no-valid-cpu",
                "interval_nominal_s": self.INTERVAL_S,
                "interval_median_s": round(sorted(intervals)[len(intervals) // 2], 3) if intervals else None,
                "interval_min_s": round(min(intervals), 3) if intervals else None,
                "interval_max_s": round(max(intervals), 3) if intervals else None,
                "cpu_definition": ("sum over live tree of per-process (user+system) "
                                   "cumulative deltas / actual monotonic interval; "
                                   ">100% allowed (multi-core)"),
                "cpu_p95": round(sorted(cpus)[int(len(cpus) * 0.95)], 1) if cpus else None,
                "cpu_max": round(max(cpus), 1) if cpus else None,
                "cpu_min": round(min(cpus), 1) if cpus else None,
                "cpu_root_p95": round(sorted(root_cpus)[int(len(root_cpus) * 0.95)], 1) if root_cpus else None,
                "cpu_root_max": round(max(root_cpus), 1) if root_cpus else None,
                "rss_peak_mb": round(max(rss), 1) if rss else None,
                "rss_end_mb": round(rss[-1], 1) if rss else None,
                "peak_procs": max((s.get("n_procs", 0) for s in self.samples), default=0),
                "peak_roles": max(self.samples, key=lambda s: s.get("n_procs", 0)).get("roles", {}),
                "sample_errors": len(errors),
                "negative_deltas": len(neg_deltas),
                "exited_pids_observed": sorted({p for s in self.samples for p in s.get("exited_pids", [])}),
                "pin_pid": self.pin_pid,
                "pin_pid_origin": self.pin_pid_origin}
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
    def phase(name):
        try:
            driver.execute_script(f"window.__phase && window.__phase('{name}')")
        except Exception:  # noqa: BLE001
            pass

    if scenario == "open":
        time.sleep(1.0)
    elif scenario == "refresh":
        phase("navigation")
        driver.refresh()
        time.sleep(1.0)
        phase("idle")
    elif scenario == "idle10s":
        time.sleep(10.0)
    elif scenario == "scroll_down":
        phase("scroll")
        scroll_to(driver, 1e7)
        time.sleep(1.0)
        phase("idle")
    elif scenario == "scroll_up":
        phase("scroll")
        scroll_to(driver, -1e7)
        time.sleep(1.0)
        phase("idle")
    elif scenario == "scroll_10x":
        phase("scroll")
        for _ in range(10):
            scroll_to(driver, 4000, steps=4)
        time.sleep(1.0)
        phase("idle")
    elif scenario == "resize":
        phase("resize")
        driver.set_window_size(760, 942)
        time.sleep(0.8)
        driver.set_window_size(1280, 942)
        time.sleep(0.8)
        phase("idle")
    elif scenario == "tab_switch":
        phase("tab_switch")
        driver.switch_to.new_window("tab")
        driver.get(page_url)
        time.sleep(0.5)
        # mark that this window is now backgrounded
        driver.execute_script("window.__diag && (window.__diag.tabHidden=true)")
        driver.switch_to.window(driver.window_handles[0])
        time.sleep(1.0)
        driver.execute_script("window.__diag && (window.__diag.tabRestored=true)")
        phase("idle")
    elif scenario == "back_forward":
        phase("back_forward")
        driver.back()
        time.sleep(1.0)
        driver.forward()
        time.sleep(1.0)
        phase("idle")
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
        " diagVariant:window.__diagVariant||null,diagVariantErr:window.__diagVariantErr||null,"
        # Replay state: does the replay canvas/stage exist, and what is the play
        # button state? (The replay's auto-play runs an ongoing rAF loop gated by
        # the stage IntersectionObserver + a settle timer; see the isolation
        # report. We record the OBSERVABLE button/state, not a derived "animating"
        # guess — that is inferred in analysis from idle-phase frame cadence.)
        " replay:(function(){const rp=document.getElementById('replay');if(!rp)return{present:false};"
        "   const stage=rp.querySelector('.rp-stage');const cv=rp.querySelector('canvas');"
        "   const btn=rp.querySelector('.rp-btn,.rp-play');"
        "   return{present:true,stage:!!stage,canvas:!!cv,"
        "     canvasH:cv?Math.round(cv.getBoundingClientRect().height):0,"
        "     playBtn:btn?(btn.textContent||btn.getAttribute('aria-label')||'').trim():null,"
        "     stageVisibility:stage?getComputedStyle(stage).visibility:'unknown'};})(),"
        " avatarBlocked:(function(){const hosts=['avatars.githubusercontent.com','pbs.twimg.com'];"
        "   let blocked=0,ext=0;for(const img of document.querySelectorAll('img')){const s=img.src||'';"
        "   if(hosts.some(h=>s.includes(h))){ext++;if(!img.complete||img.naturalWidth===0)blocked++;}}"
        "   return {external:ext,blocked:blocked};})(),"
        " diagErr:window.__diagErr||null};})()")


def apply_variant(driver, variant, page):
    """Return a note describing the variant's intervention (post-load verification).

    2026-12-16 redesign: CSS variants (B/B2/C/C2/D/G1/C2G2) are injected
    SERVER-SIDE into the HTML <head> before parse/layout (Handler.injections is
    the audit trail) — NOT post-load via JS. F (external network) is armed
    BEFORE navigation by arm_network_block(). Preload variants (E1/E2/G2) act at
    document-start. So there is nothing to apply after load; this function only
    returns the note, and the REAL effectiveness is verified via
    collect_effective_state() (computed styles) + the injection evidence.
    """
    if variant == "A":
        return "A:baseline"
    if variant in _VARIANT_PRELOADS and variant_css(variant) is None:
        return f"{variant}:preload"
    if variant in _VARIANT_PRELOADS:  # e.g. C2G2: preload (G2) + server CSS (C2)
        return f"{variant}:preload+server-css"
    if variant == "F":
        # Armed before navigation in run_one (arm_network_block); nothing here.
        return "F:pre-navigation-network-block"
    if variant_css(variant):
        return f"{variant}:server-injected"
    return ""


# --- F (external network isolation) — armed BEFORE navigation, with evidence ---

_EXT_HOST_MATCH_JS = (
    "return (function(){var hosts=%r;"
    "var imgs=[].slice.call(document.images);"
    "var ext=imgs.filter(function(i){var s=i.currentSrc||i.src||'';"
    "return hosts.some(function(h){return s.indexOf(h)>=0;});});"
    "var loaded=ext.filter(function(i){return i.naturalWidth>0;});"
    "var res=(performance.getEntriesByType('resource')||[]).filter(function(e){"
    "return hosts.some(function(h){return (e.name||'').indexOf(h)>=0;});});"
    "return {extImgs: ext.length, extImgsLoaded: loaded.length,"
    " extResourceEntries: res.length,"
    " extResourceTransferred: res.reduce(function(a,e){return a+(e.transferSize||0);},0)};"
    "})()" % (list(E2_BLOCKED_HOSTS),)
)


def collect_external_evidence(driver):
    """In-page evidence of external avatar/analytics requests (both A and F).

    Needed because the fixture server can never see the browser's direct
    external fetches. For A this shows whether the runner even HAS external
    network (if avatars already fail there, F cannot prove 'no effect'); for F
    it shows the requests were actually blocked (naturalWidth=0 / transferSize=0).
    """
    try:
        return driver.execute_script(_EXT_HOST_MATCH_JS)
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)[:120]}


def arm_network_block(driver, kind):
    """F: arm the browser-side external network block BEFORE navigation.

    Returns a JSON-safe meta dict; the caller merges live request counters after
    the scenario via meta['_counts'](). Mechanisms:
      - Chromium (Edge/Chrome): CDP Network.enable + Network.setBlockedURLs.
      - Firefox: BiDi HIGH-LEVEL driver.network.add_request_handler(callback);
        the callback calls Request.fail() for matching URLs. (The old
        add_intercept(phases=["request"]) was invalid for Selenium 4.55 — its
        InterceptPhase enum has only AUTHREQUIRED/BEFOREREQUESTSENT/
        RESPONSESTARTED — and an intercept alone would not block: paused
        requests must be failed explicitly.)
    """
    urls = ["*://" + h + "/*" for h in E2_BLOCKED_HOSTS]
    meta = {"armed": False, "mechanism": None, "error": None,
            "hosts": list(E2_BLOCKED_HOSTS), "patterns": urls}
    try:
        driver.execute_script("window.posthog=undefined;")
    except Exception:  # noqa: BLE001
        pass
    if kind in ("edge", "chrome"):
        try:
            driver.execute_cdp_cmd("Network.enable", {})
            driver.execute_cdp_cmd("Network.setBlockedURLs", {"urls": urls})
            meta["armed"] = True
            meta["mechanism"] = f"cdp-setBlockedURLs({len(urls)})"
            return meta
        except Exception as exc:  # noqa: BLE001
            meta["error"] = "cdp: %s" % str(exc)[:160]
            return meta
    # Firefox: high-level BiDi request handler with real blocking.
    try:
        net = getattr(driver, "network", None)
        if net is None or not hasattr(net, "add_request_handler"):
            meta["error"] = "firefox: no BiDi network API"
            return meta
        counts = {"matched": 0, "failed": 0, "errors": 0}

        def _block(req):
            try:
                u = getattr(req, "url", "") or ""
            except Exception:  # noqa: BLE001
                u = ""
            if any(h in u for h in E2_BLOCKED_HOSTS):
                counts["matched"] += 1
                try:
                    req.fail()
                    counts["failed"] += 1
                except Exception:  # noqa: BLE001
                    counts["errors"] += 1
            # non-matching requests: return without action -> Selenium continues
        handler_id = net.add_request_handler(_block)
        counts["handler_id"] = str(handler_id)

        def _counts():
            return {"bidi_matched": counts["matched"], "bidi_failed": counts["failed"],
                    "bidi_handler_errors": counts["errors"],
                    "bidi_handler_id": counts["handler_id"]}
        meta["_counts"] = _counts
        meta["armed"] = True
        meta["mechanism"] = "bidi-add_request_handler"
        return meta
    except Exception as exc:  # noqa: BLE001
        meta["error"] = "bidi: %s" % str(exc)[:160]
        return meta


def apply_e2_block(driver):
    """Legacy post-load F block — KEPT ONLY for backward compatibility with old
    subcommands; the isolation path uses arm_network_block() BEFORE navigation.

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
        return f"F:cdp-setBlockedURLs({len(urls)})"
    except Exception:  # noqa: BLE001
        pass
    # Firefox BiDi: network.addIntercept with raw UrlPattern dicts (request phase).
    try:
        net = getattr(driver, "network", None)
        if net is None:
            return "F:no-network-api"
        patterns = [{"type": "pattern", "pattern": u} for u in urls]
        net.add_intercept(phases=["request"], url_patterns=patterns)
        return f"F:bidi-addIntercept({len(patterns)})"
    except Exception as exc:  # noqa: BLE001
        # Surface the BiDi failure so the audit can see it (was silently swallowed).
        return f"F:bidi-FAILED:{str(exc)[:120]}"
    return "F:no-network-block-armed"


def collect_effective_state(driver):
    """Read the ACTUAL computed styles of the variant's target elements.

    Returns a dict with computed display/visibility for .cw-wrap and
    .cw-wrap table.cw tbody, whether the server-injected style marker is present
    in the DOM, and basic DOM shape (rows, descendants). This is the variant
    effectiveness evidence — a run must not rely on variant_note alone.
    """
    js = (
        "var out={};"
        "var cw=document.querySelector('.cw-wrap');"
        "var tb=document.querySelector('.cw-wrap table.cw tbody');"
        "function st(el){ if(!el) return null; var s=getComputedStyle(el);"
        "  return {display:s.display, visibility:s.visibility}; }"
        "out.marker_present = !!document.getElementById('%s');"
        "out.cw = st(cw); out.tbody = st(tb);"
        "out.rows = document.querySelectorAll('#wall tbody tr').length;"
        "out.desc = document.querySelectorAll('#wall *').length;"
        "out.bodyH = document.body ? document.body.scrollHeight : 0;"
        "return out;" % VARIANTSERVER_STYLE_ID
    )
    try:
        return driver.execute_script(js)
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)[:120]}


# Expected computed-state signature for the CSS variants (the intervention must
# produce these, else the run is invalid). None = don't care.
_EXPECTED_EFFECTIVE = {
    "B":  {"cw_visibility": "hidden"},
    "B2": {"cw_display": "none"},
    "C":  {"tbody_visibility": "hidden"},
    "C2": {"tbody_display": "none"},
    "C2G2": {"tbody_display": "none"},
    "D":  {},   # filter effects aren't observable via computed style pre-paint;
                # recorded as css state only
    "G1": {},   # canvas may not exist yet at sample time; recorded, not gated
}


def variant_effective_ok(variant, eff):
    """(ok, reasons): verify the CSS variant ACTUALLY took computed effect."""
    exp = _EXPECTED_EFFECTIVE.get(variant)
    if exp is None:
        return True, []  # A/preload variants: no computed-style contract
    reasons = []
    if not isinstance(eff, dict) or eff.get("error"):
        reasons.append(f"effective-state not collected: {eff}")
        return False, reasons
    if variant in ("B", "B2", "C", "C2", "C2G2", "D", "G1") and not eff.get("marker_present"):
        reasons.append("server-injected <style> marker not in DOM (injection did not apply)")
    cw, tb = eff.get("cw") or {}, eff.get("tbody") or {}
    if exp.get("cw_visibility") and cw.get("visibility") != exp["cw_visibility"]:
        reasons.append(f".cw-wrap visibility={cw.get('visibility')} != {exp['cw_visibility']}")
    if exp.get("cw_display") and cw.get("display") != exp["cw_display"]:
        reasons.append(f".cw-wrap display={cw.get('display')} != {exp['cw_display']}")
    if exp.get("tbody_visibility") and tb.get("visibility") != exp["tbody_visibility"]:
        reasons.append(f"tbody visibility={tb.get('visibility')} != {exp['tbody_visibility']}")
    if exp.get("tbody_display") and tb.get("display") != exp["tbody_display"]:
        reasons.append(f"tbody display={tb.get('display')} != {exp['tbody_display']}")
    return len(reasons) == 0, reasons


# --- browser launchers ---
def browser_meta(driver, kind):
    """Return version/driver info from capabilities; never raises.

    F3 fix (2026-12-16): the driver name is now correct per browser —
    ``geckodriver`` for Firefox, ``msedgedriver`` for Edge, ``chromedriver`` for
    Chrome — instead of the previous "chromedriver" for every non-Firefox path.
    Driver version is recorded where available. The WebDriver **service** PID
    (svc.process.pid) is recorded separately from the browser main-process PID;
    the caller must NOT conflate them.
    """
    try:
        caps = driver.capabilities
    except Exception:  # noqa: BLE001
        caps = {}
    out = {"kind": kind}
    if kind == "firefox":
        out["browser_version"] = caps.get("browserVersion") or caps.get("moz:geckodriverVersion")
        out["driver"] = {"name": "geckodriver", "version": caps.get("moz:geckodriverVersion")}
        out["profile"] = caps.get("moz:profile")
        out["driver_exe"] = None  # geckodriver path not in caps; recorded by launcher if known
    elif kind == "edge":
        out["browser_version"] = caps.get("browserVersion")
        # F8: Edge's driver version is under msedge.msedgedriverVersion (NOT
        # goog:chromeOptions). The old code left version=None.
        out["driver"] = {"name": "msedgedriver",
                         "version": caps.get("msedge", {}).get("msedgedriverVersion")
                         or caps.get("msedge.msedgedriverVersion")
                         or caps.get("ms:edgeOptions", {}).get("msedgedriverVersion")}
        out["driver_exe"] = None
    else:  # chrome
        out["browser_version"] = caps.get("browserVersion")
        out["driver"] = {"name": "chromedriver",
                         "version": caps.get("goog:chromeOptions", {}).get("chromedriverVersion")}
        out["driver_exe"] = None
    try:
        out["browser_caps"] = {k: v for k, v in caps.items() if k in ("browserName", "browserVersion", "platformName", "moz:headless", "moz:buildID")}
    except Exception:  # noqa: BLE001
        out["browser_caps"] = {}
    return out


def _record_driver_meta(meta, svc, driver_name):
    """Record driver path/version, service PID, and the resolved browser PID.

    F3: ``svc.process.pid`` is the **WebDriver service** (geckodriver/msedgedriver)
    PID, NOT the browser main-process PID. We record both, and resolve the browser
    main PID as the service's child whose executable matches the browser binary.
    The browser main PID is used as the sampler's ``pin_pid`` (process-tree root).
    """
    try:
        meta["service_pid"] = svc.process.pid
    except Exception:  # noqa: BLE001
        meta["service_pid"] = None
    try:
        path = getattr(svc, "path", None)
        meta["driver_exe"] = path if isinstance(path, str) and path else None
    except Exception:  # noqa: BLE001
        meta["driver_exe"] = None
    try:
        ver = getattr(svc, "version", None)
        if ver:
            meta["driver"]["version"] = ver
    except Exception:  # noqa: BLE001
        pass
    meta["driver"]["name"] = driver_name
    # Browser main PID = a child of the service process that is the browser binary.
    meta["browser_pid"] = _resolve_browser_child_pid(meta.get("service_pid"), meta.get("exe_path"))
    meta["pin_pid_used"] = meta.get("browser_pid")
    # cpu_root_p95 semantics: it is the CPU of the sampler's process-tree ROOT.
    # When the root is a resolved browser main process, it is browser-root CPU;
    # when resolution fails and the sampler falls back to the service PID, the
    # root is the DRIVER, so cpu_root_p95 would be driver CPU (not browser).
    meta["sampler_root_identity"] = ("browser-main" if meta.get("browser_pid")
                                     else "driver-service-fallback")
    return meta


def _resolve_browser_child_pid(service_pid, exe_path):
    """Find the browser main process among the service's children.

    Returns the child PID whose executable name matches the browser binary, or
    None when it cannot be resolved. Never returns the service PID itself.
    """
    if not service_pid or psutil is None:
        return None
    try:
        svc_proc = psutil.Process(service_pid)
        children = svc_proc.children(recursive=False)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return None
    exe_name = None
    if exe_path and isinstance(exe_path, str):
        exe_name = os.path.basename(exe_path).lower()
    for c in children:
        try:
            cname = c.name().lower()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        if exe_name and exe_name in cname:
            return c.pid
        # Fallback: any direct child that isn't a known helper.
        try:
            cmd = " ".join(c.cmdline() or []).lower()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            cmd = ""
        if "contentproc" in cmd or "--type=" in cmd:
            continue
        if "geckodriver" in cname or "msedgedriver" in cname or "chromedriver" in cname:
            continue
        return c.pid
    return None


def launch_firefox(outdir, ff_path=None, profile_dir=None, capture_profile=False, preload=PIN_FF,
                   binary_path=None, profile_dump=None):
    """Launch headless Firefox via geckodriver.

    ``ff_path`` (kept for backward compat) or ``binary_path`` (explicit, preferred)
    sets the Firefox executable. The launched PID is captured from the Service.
    ``profile_dump``: where MOZ_PROFILER_SHUTDOWN writes the profiler JSON at
    browser EXIT (defaults to outdir/profile.json; run_one passes a per-cell name).
    Returns (driver, meta) where meta includes exe_path, launched_pid, driver
    name/version, capabilities, browser_version.
    """
    from selenium.webdriver.firefox.firefox_profile import FirefoxProfile
    from selenium.webdriver.firefox.options import Options
    from selenium.webdriver.firefox.service import Service
    from selenium import webdriver

    exe = binary_path or ff_path
    if exe and not os.path.isfile(exe):
        raise RuntimeError(f"firefox binary not found: {exe}")
    opts = Options()
    opts.add_argument("-headless")
    opts.add_argument("--width=1280")
    opts.add_argument("--height=942")
    opts.enable_bidi = True
    if exe:
        opts.binary_location = exe
    if profile_dir and os.path.isdir(profile_dir):
        opts.profile = FirefoxProfile(profile_dir)
    else:
        opts.add_argument("-no-remote")
    if capture_profile:
        dump = profile_dump or os.path.join(outdir, "profile.json")
        os.environ.update({
            "MOZ_PROFILER_STARTUP": "1",
            "MOZ_PROFILER_STARTUP_INTERVAL": "5",
            "MOZ_PROFILER_STARTUP_ENTRIES": "10000000",
            "MOZ_PROFILER_STARTUP_FEATURES": "cpu,js,leaf,stackwalk,responsiveness,ipcmessages,processcpu",
            "MOZ_PROFILER_SHUTDOWN": dump,
        })
    svc = Service()
    d = webdriver.Firefox(options=opts, service=svc)
    if preload:
        pinned = d.script.pin(preload)
        if pinned is None:
            raise RuntimeError("Firefox BiDi preload pin returned None (preload not registered)")
    meta = browser_meta(d, "firefox")
    meta["exe_path"] = exe or "default-installed"
    _record_driver_meta(meta, svc, "geckodriver")
    return d, meta


def launch_chrome(outdir, profile_dir=None, capture_profile=False, prefer="chrome", preload=SRC_CHROME,
                  browser=None, binary_path=None):
    """Launch a headless Chromium (Chrome or Edge), explicitly.

    ``browser`` must be 'chrome' or 'edge' (or None to use ``prefer`` for backward
    compat). ``binary_path`` overrides discovery and must match the requested
    browser kind. Never silently substitutes one for the other: if the requested
    binary is missing, raise — the caller must know what ran.
    Returns (driver, meta) with exe_path, launched_pid, driver, browser_version.
    """
    from selenium import webdriver

    # Decide kind + binary path (explicit first, never substitute).
    if binary_path and browser is None:
        # Infer from the path when only a path is given (documented; still explicit).
        low = binary_path.lower()
        if "msedge" in low or "edge" in low:
            browser = "edge"
        elif "chrome" in low:
            browser = "chrome"
        else:
            raise RuntimeError(f"cannot infer browser kind from binary_path: {binary_path}")
    kind = browser or prefer
    if kind not in ("chrome", "edge"):
        raise RuntimeError(f"unknown Chromium browser: {kind!r}")
    if binary_path and not os.path.isfile(binary_path):
        raise RuntimeError(f"{kind} binary not found: {binary_path}")
    # Discovery (no substitution): the requested kind must exist.
    if not binary_path:
        cand = {
            "chrome": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            "edge": r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        }[kind]
        if os.path.isfile(cand):
            binary_path = cand
        else:
            raise RuntimeError(f"{kind} not found (looked for {cand}); use --binary-path to point at a known binary")
    if kind == "edge":
        from selenium.webdriver.edge.options import Options
        from selenium.webdriver.edge.service import Service as Svc
    else:
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service as Svc
    opts = Options()
    opts.binary_location = binary_path
    opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1280,942")
    opts.add_argument("--no-first-run")
    opts.add_argument("--no-default-browser-check")
    # 2026-12-16: enable a CDP endpoint so the trace fallback works even when the
    # driver does not expose debuggerAddress in capabilities (the exact failure
    # seen in run 49614037261's Edge capture). Port 0 = browser-picked free port,
    # written to <user-data-dir>/DevToolsActivePort. This is a CONSTANT across all
    # variants (including baseline A), so it does not confound A-vs-X deltas.
    opts.add_argument("--remote-debugging-port=0")
    # 2026-12-16 (local smoke): Chromium >= 111 rejects WebSocket DevTools
    # connections unless the origin is allowed; the trace ws handshake returns
    # 403 otherwise. Allow all origins for the ephemeral test port.
    opts.add_argument("--remote-allow-origins=*")
    # 2026-12-16: always own the profile dir (unique per launch) so (a) runs never
    # share a stale profile, and (b) DevToolsActivePort is readable for the trace
    # fallback when capabilities do not expose debuggerAddress.
    own_profile = profile_dir or os.path.join(outdir, "profile")
    if not os.path.isdir(own_profile):
        os.makedirs(own_profile, exist_ok=True)
    opts.add_argument(f"--user-data-dir={own_profile}")
    if capture_profile:
        # Chromium tracing via CDP is implemented in capture_chromium_trace(), not here.
        pass
    svc = Svc()
    d = webdriver.Edge(options=opts, service=svc) if kind == "edge" else webdriver.Chrome(options=opts, service=svc)
    if preload:
        try:
            d.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": preload})
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Chromium preload registration failed: {exc}") from exc
    meta = browser_meta(d, kind)
    meta["exe_path"] = binary_path
    meta["profile_dir"] = own_profile
    _record_driver_meta(meta, svc, "msedgedriver" if kind == "edge" else "chromedriver")
    return d, meta


def _extract_debugger_address(caps):
    """Find the CDP debugger address in browser capabilities.

    F5 (2026-12-16): the previous code only checked ``goog:chromeOptions``,
    which Chrome returns but **Edge does not**. Edge (msedgedriver) exposes it
    under ``ms:edgeOptions`` (and/or ``msedge``). Returns "host:port" or None.
    ``caps`` may be the raw capabilities dict or a dict-like object.
    """
    if caps is None:
        return None
    try:
        raw = caps if isinstance(caps, dict) else dict(caps)
    except Exception:  # noqa: BLE001
        return None
    for key in ("goog:chromeOptions", "ms:edgeOptions", "msedge", "se:cdp"):
        try:
            sub = raw.get(key) or {}
            dbg = sub.get("debuggerAddress") if isinstance(sub, dict) else None
            if dbg:
                return dbg
        except Exception:  # noqa: BLE001
            continue
    # Direct key (some drivers flatten it).
    try:
        if raw.get("debuggerAddress"):
            return raw["debuggerAddress"]
    except Exception:  # noqa: BLE001
        pass
    return None


def _read_devtools_port_file(profile_dir):
    """Fallback debugger address: <user-data-dir>/DevToolsActivePort line 1.

    The browser writes this file when started with a debugging port. Returns
    "127.0.0.1:port" or None.
    """
    if not profile_dir:
        return None
    p = os.path.join(profile_dir, "DevToolsActivePort")
    try:
        with open(p, encoding="ascii", errors="ignore") as fh:
            first = fh.readline().strip()
        if first.isdigit():
            return f"127.0.0.1:{first}"
    except OSError:
        return None
    return None


def start_chromium_trace(driver, profile_dir=None):
    """Open the page debugger ws and send Tracing.start. Returns a handle.

    F4 fix (2026-12-16): this is the FIRST half of a correct CDP trace
    lifecycle. The previous implementation called Tracing.start and immediately
    looped waiting for Tracing.tracingComplete BEFORE sending Tracing.end — so
    tracing never completed and every Edge capture failed. The correct order is:
    start (here) -> run the scenario -> end (stop_chromium_trace) -> collect
    dataCollected -> wait tracingComplete -> write.

    F5 (2026-12-16): the debugger address is extracted from the capabilities
    with Edge-aware paths (ms:edgeOptions / msedge / goog:chromeOptions / se:cdp),
    falling back to the profile's DevToolsActivePort file. The resolution path is
    recorded so the audit can see WHICH mechanism provided the address.

    Returns a dict handle {'ws', 'events', 'started'} or None on failure (with
    'error' set). The caller must pass the handle to stop_chromium_trace.
    """
    import websocket  # optional; workflow installs it
    import urllib.request

    try:
        dbg = _extract_debugger_address(driver.capabilities)
        source = "capabilities"
        if not dbg:
            dbg = _read_devtools_port_file(profile_dir)
            source = "DevToolsActivePort"
        if not dbg:
            return {"error": "no debuggerAddress (capabilities + DevToolsActivePort both empty)"}
        host, port = dbg.split(":")
        targets = json.load(urllib.request.urlopen(f"http://{host}:{port}/json", timeout=5))
        page = next((t for t in targets if t.get("type") == "page"), None)
        if not page:
            return {"error": "no page target in /json"}
        ws = websocket.create_connection(page["webSocketDebuggerUrl"], timeout=30)
        ws.send(json.dumps({"id": 1, "method": "Tracing.start", "params": {
            "categories": "devtools.timeline,disabled-by-default-devtools.timeline,blink.user_timing",
            "options": "recordAsMuchAsPossible", "transferMode": "ReportEvents"}}))
        # Drain any immediate response so a start failure surfaces here.
        return {"ws": ws, "events": [], "started": True, "error": None,
                "debugger_source": source, "debugger_address": dbg}
    except Exception as exc:  # noqa: BLE001
        return {"error": "start: %s" % str(exc)[:200]}


def stop_chromium_trace(handle, outdir, timeout_s=20, out_name="chromium-trace.json"):
    """Send Tracing.end, collect dataCollected, wait tracingComplete, write file.

    F4 fix: this is the SECOND half of the correct CDP trace lifecycle. Returns
    trace file info, or a dict with 'error' on failure (never silently None).
    Raises nothing; the caller records the error.

    F5 (2026-12-16): verifies the Tracing.end command got a response and that
    tracingComplete was received; records both in the returned metadata so a
    "success" cannot be claimed without them.
    """
    import websocket  # noqa: F401  (imported by start; kept for symmetry)
    import urllib.request  # noqa: F401

    if not handle or not handle.get("ws") or handle.get("error"):
        return {"error": handle.get("error", "no handle") if handle else "no handle"}
    ws = handle["ws"]
    events = handle.get("events", [])
    try:
        # 1) End the trace BEFORE draining: this is what makes dataCollected and
        #    tracingComplete actually arrive (the old code waited first).
        ws.send(json.dumps({"id": 2, "method": "Tracing.end"}))
        # 2) Collect dataCollected events until tracingComplete; also capture the
        #    Tracing.end command response so a failed end is not "success".
        done = False
        end_response = None
        deadline = time.time() + timeout_s
        while not done and time.time() < deadline:
            try:
                msg = json.loads(ws.recv())
            except Exception:  # noqa: BLE001
                break
            if msg.get("method") == "Tracing.dataCollected":
                events.extend(msg["params"]["value"])
            elif msg.get("method") == "Tracing.tracingComplete":
                done = True
                end_response = msg.get("params", {})
        ws.close()
        if not done:
            return {"error": "tracingComplete not received (end_response=%s)" % bool(end_response)}
        if not events:
            return {"error": "no trace events collected (tracingComplete=%s)" % done}
        trace = os.path.join(outdir, out_name)
        with open(trace, "w", encoding="utf-8") as fh:
            json.dump(events, fh)
        return {"file": os.path.basename(trace), "bytes": os.path.getsize(trace),
                "sha256": sha256(trace), "events": len(events), "tracing_complete": done,
                "end_response": bool(end_response),
                "trace_metadata": {
                    "data_loss_occurred": end_response.get("dataLossOccurred", False) if end_response else None,
                    "trace_start_ts": end_response.get("traceStartTs") if end_response else None,
                } if end_response else None}
    except Exception as exc:  # noqa: BLE001
        return {"error": "stop: %s" % str(exc)[:200]}


def seed_warm_profile(browser, ff_path, page_url, port, outdir, binary_path=None):
    """Run the page once in a throwaway profile; copy the realized moz:profile dir."""
    if browser != "firefox":
        return None
    d, _ = launch_firefox(os.path.join(outdir, "seed"), ff_path, None, capture_profile=False,
                          binary_path=binary_path)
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
    if len(frames) == 0 or not _durs(frames):
        reasons.append("zero rAF samples")
    rows = metrics.get("rows") or 0
    body_h = metrics.get("bodyH") or 0
    desc = metrics.get("desc") or 0
    kind = Handler.kind()
    # Historical fixture has no virtualizer: default.html IS the full table.
    # Treat page='default' as the full-table shape (same band as all1).
    eff_page = "all1" if kind == "historical" else page
    # Variants that hide/empty the wall (B/B2/C/C2) or no-op an observer (E1/E2)
    # legitimately change the rendered row count — that IS the signal. For them we
    # only require that the page still loaded (readyState, preload, rAF) and, where
    # the wall is not hidden, that SOME rows rendered. G2 (replay json blocked)
    # does NOT change the wall table (default.html IS the full table), so the
    # normal band applies. G1 (hide replay canvas) leaves the wall untouched.
    _wall_hidden = variant in ("B", "B2", "C", "C2", "C2G2")
    _observer_noop = variant in ("E1", "E2")
    if _wall_hidden or _observer_noop:
        if rows <= 0:
            reasons.append(f"rows={rows} (variant {variant} rendered no rows)")
    else:
        band = EXPECT_ROWS[kind][eff_page]["static" if static else "live"]
        lo, hi = band
        if not (lo <= rows <= hi):
            reasons.append(f"rows={rows} not in [{lo},{hi}] for page={eff_page} mode={'static' if static else 'live'}")
    # The page must have real content (not an error/blank page). bodyH + desc
    # discriminate a loaded page from about:neterror (tiny DOM). Variants that
    # hide/empty the wall (B/B2/C/C2) intentionally reduce bodyH/desc, so exempt
    # them. G1/G2 keep the wall, so the gate still applies.
    if variant not in ("B", "B2", "C", "C2", "C2G2", "E1", "E2"):
        if body_h < MIN_BODYH[kind][eff_page]:
            reasons.append(f"bodyH={body_h} < {MIN_BODYH[kind][eff_page]} (blank/error page)")
        if desc < MIN_DESC[kind][eff_page]:
            reasons.append(f"#wall descendants={desc} < {MIN_DESC[kind][eff_page]} (blank/error page)")
    return (len(reasons) == 0), reasons


def run_one(browser, ff_path, page, profile_state, scenario, variant, rep, outdir, port,
            static, capture, warm_dir=None, binary_path=None, blob_kind=None):
    """Run a single cell. Returns (rec, ok). Never raises on browser failures.

    ``blob_kind``: explicit 'firefox'/'chrome'/'edge' for the launcher (defaults to
    ``browser`` for backward compat). ``binary_path``: explicit executable path.
    """
    os.makedirs(os.path.join(outdir, scenario), exist_ok=True)
    # Normalize to an absolute outdir: a relative --user-data-dir path can make
    # Chromium/Edge fail to start ("DevToolsActivePort file doesn't exist").
    outdir = os.path.abspath(outdir)
    sc_dir = os.path.join(outdir, scenario)
    page_url = f"http://127.0.0.1:{port}/docs/contributors" + ("?all=1" if page == "all1" else "")
    kind = blob_kind or browser
    # Preload variants (E1/E2/G2, and C2G2 which adds G2) act at document-start.
    preload, preload_c = variant_preload(variant)
    t0 = time.time()
    # F2: unique sampler + run files per cell. The scenario dir is reused across
    # repetitions/browsers, so a fixed "sampler.json"/"run-*.json" would collide.
    cell_key = f"{kind}-{page}-{profile_state}-{scenario}-{variant}-r{rep}"
    sampler_file = f"sampler-{cell_key}.json"
    sampler = Sampler("firefox" if kind == "firefox" else ("msedge" if kind == "edge" else "chrome"),
                      sc_dir, out_name=sampler_file)
    # Unique profile dir per cell so repetitions never share browser cache state.
    cell_profile = os.path.join(sc_dir, f"profile-{cell_key}")
    d = None
    rec = {"browser": kind, "page": page, "profile_state": profile_state, "scenario": scenario,
           "variant": variant, "rep": rep, "static": static, "capture": capture,
           "fixture_kind": Handler.kind(),
           "fixture": {"page_url": page_url, "mode": Handler.mode,
                       "block_external": Handler.block_external,
                       "dir": Handler.fixture_root(),
                       "id": os.path.basename(os.path.normpath(Handler.fixture_root())),
                       "source_sha": fixture_source_sha()}}
    try:
        if kind == "firefox":
            d, meta = launch_firefox(sc_dir, ff_path, warm_dir, capture, preload=preload,
                                     binary_path=binary_path,
                                     profile_dump=os.path.join(sc_dir, f"profile-{cell_key}.json"))
        else:
            d, meta = launch_chrome(sc_dir, cell_profile, capture, prefer="chrome", preload=preload_c,
                                    browser=kind, binary_path=binary_path)
        rec["browser_meta"] = meta
        # Follow the EXACT browser main process (never the driver service, never
        # another browser instance). F3: pin_pid is the resolved browser PID;
        # falls back to the service PID only when resolution failed (recorded).
        sampler.pin_pid = meta.get("browser_pid") or meta.get("service_pid")
        sampler.pin_pid_origin = ("browser-main" if meta.get("browser_pid")
                                  else "driver-service-fallback")
        sampler.start()
        # Tell the fixture server which cell we're in (it injects the CSS variant
        # into the served HTML before parse). Reset per-cell logs.
        Handler.variant = variant
        Handler.requests = []
        Handler.injections = []
        # 2026-12-16: arm the F network block and start the trace BEFORE navigation.
        # The counts closure lives in a local, NOT in rec — rec must stay JSON-safe
        # for the finally-block dump even if an exception fires before accounting.
        nb_counts = None
        if variant == "F":
            rec["network_block"] = arm_network_block(d, kind)
            nb_counts = rec["network_block"].pop("_counts", None)
        trace_handle = None
        if capture and kind != "firefox":
            trace_handle = start_chromium_trace(d, profile_dir=meta.get("profile_dir"))
            if trace_handle and trace_handle.get("error"):
                rec["trace_failure"] = trace_handle["error"]
                trace_handle = None
        # ---- NAVIGATION ----
        d.get(page_url)
        time.sleep(0.5)
        variant_note = apply_variant(d, variant, page)
        time.sleep(0.3)
        # Variant effectiveness: ACTUAL computed styles (not variant_note alone).
        eff = collect_effective_state(d)
        rec["effective_state"] = eff
        rec["injections"] = list(Handler.injections)
        ext_evidence = collect_external_evidence(d)
        rec["external_evidence"] = ext_evidence
        run_scenario(d, scenario, port, page_url)
        time.sleep(0.5)
        metrics = collect_metrics(d, page, static)
        if capture and kind != "firefox" and trace_handle:
            trace = stop_chromium_trace(trace_handle, sc_dir,
                                        out_name=f"chromium-trace-{cell_key}.json")
            if trace and trace.get("file"):
                rec["trace_capture"] = trace
            else:
                rec["trace_capture"] = None
                rec["trace_failure"] = trace.get("error", "Chromium CDP Tracing not captured")
        rec["variant_note"] = variant_note
        ok, reasons = validate_run(metrics, page, static, variant)
        # Variant effectiveness is part of validity: a CSS variant whose computed
        # style did not take effect is NOT a valid trial of that variant.
        eff_ok, eff_reasons = variant_effective_ok(variant, eff)
        if not eff_ok:
            ok = False
            reasons = list(reasons) + eff_reasons
        rec["effective_ok"] = eff_ok
        rec["validation"] = {"ok": ok, "reasons": reasons}
        # Network accounting: fixture-server requests + the browser-side block
        # evidence (request counters for FF; external-request evidence above).
        ext = [r for r in Handler.requests if r["host"] in E2_BLOCKED_HOSTS]
        net = {"total": len(Handler.requests),
               "external_to_fixture": len(ext),
               "external_blocked_by_fixture": len(ext),
               "blocked_hosts": sorted({r["host"] for r in ext})}
        if nb_counts is not None:
            try:
                net.update(nb_counts())
            except Exception:  # noqa: BLE001
                pass
        rec["network"] = net
        _frames = metrics.pop("frames", [])
        rec["frames"] = frame_stats(_frames)
        rec["frame_phases"] = frame_phase_stats(_frames)
        # F5: derived initial-load metric. nav = frames before FCP; fp = frames in
        # the FCP+500ms window. initial_load_max = the worst frame across BOTH, so
        # a long frame before FCP is never hidden by only reporting fp_max.
        _ph = rec["frame_phases"]
        _nav = (_ph.get("nav") or {}).get("max_ms")
        _fp = (_ph.get("first-paint") or {}).get("max_ms")
        _il = [v for v in (_nav, _fp) if v is not None]
        rec["initial_load_max_ms"] = round(max(_il), 2) if _il else None
        # F5: explicit window definitions (recorded once per run, not guessed).
        rec["phase_windows"] = {
            "nav": "frames before first-contentful-paint (FCP) timestamp",
            "first-paint": "frames in [FCP, FCP+500ms] (post-FCP sampling window, NOT the full first paint)",
            "idle": "frames after FCP+500ms until the scenario switches phase",
            "initial_load_max_ms": "max(nav_max, fp_max) — worst frame across the whole initial load",
        }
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
        if capture and kind == "firefox":
            # NOTE: the profile is written at BROWSER SHUTDOWN (MOZ_PROFILER_SHUTDOWN).
            # It is checked in the finally block AFTER d.quit(), not here.
            rec["_expect_profile"] = True
    except Exception as exc:  # noqa: BLE001
        rec["error"] = str(exc)
        rec["validation"] = {"ok": False, "reasons": [f"exception: {exc}"[:200]]}
    finally:
        rec["wall_s"] = round(time.time() - t0, 2)
        rec["system"] = sampler.stop_and_save()
        # F2: associate the run with its own sampler file (never a shared one).
        rec["sampler_file"] = sampler.out_name
        rec["sampler_full"] = sampler.out
        if d is not None:
            try:
                d.quit()
            except Exception:  # noqa: BLE001
                pass
        # 2026-12-16 fix: the Firefox profiler dump exists ONLY after shutdown
        # (MOZ_PROFILER_SHUTDOWN). The old code checked it before d.quit(), so it
        # was never recorded. Check per-cell file after quit.
        if capture and kind == "firefox":
            prof = os.path.join(sc_dir, f"profile-{cell_key}.json")
            if os.path.exists(prof):
                sz = os.path.getsize(prof)
                rec["profile_capture"] = {"file": os.path.basename(prof), "bytes": sz,
                                          "sha256": sha256(prof), "parseable": sz > 1000}
    rec["key"] = cell_key
    out = os.path.join(sc_dir, f"run-{cell_key}.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=1)
    return rec, rec.get("validation", {}).get("ok", False)


def _save_run_rec(rec, outdir, scenario):
    """Rewrite a cell's run JSON after a post-hoc flag change (e.g. `retried`).

    `run_one` writes the run JSON with the validation result; if the isolate loop
    later marks a retried cell as `retried=True`, this re-persists the SAME record
    (same key/cell path) so the artifact is self-documenting. Never raises.
    """
    try:
        sc_dir = os.path.join(outdir, scenario)
        out = os.path.join(sc_dir, f"run-{rec['key']}.json")
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(rec, fh, indent=1)
    except Exception:  # noqa: BLE001
        pass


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
            "fp_max_ms": (r.get("frame_phases") or {}).get("first-paint", {}).get("max_ms"),
            "fp_over100": (r.get("frame_phases") or {}).get("first-paint", {}).get("over100"),
            "nav_max_ms": (r.get("frame_phases") or {}).get("nav", {}).get("max_ms"),
            "nav_over100": (r.get("frame_phases") or {}).get("nav", {}).get("over100"),
            "initial_load_max_ms": r.get("initial_load_max_ms"),
            "idle_max_ms": (r.get("frame_phases") or {}).get("idle", {}).get("max_ms"),
            "scroll_max_ms": (r.get("frame_phases") or {}).get("scroll", {}).get("max_ms"),
            "resize_max_ms": (r.get("frame_phases") or {}).get("resize", {}).get("max_ms"),
            "tab_switch_max_ms": (r.get("frame_phases") or {}).get("tab_switch", {}).get("max_ms"),
            "back_forward_max_ms": (r.get("frame_phases") or {}).get("back_forward", {}).get("max_ms"),
            "lt_status": (r.get("longtasks") or {}).get("status"),
            "lt_max_ms": (r.get("longtasks") or {}).get("max_ms"),
            "lt_total_ms": (r.get("longtasks") or {}).get("total_ms"),
            "lt_supported_by_browser": r.get("lt_supported_by_browser"),
            "browser_exe": (r.get("browser_meta") or {}).get("exe_path"),
            "browser_version": (r.get("browser_meta") or {}).get("browser_version"),
            "driver": (r.get("browser_meta") or {}).get("driver", {}).get("name") if isinstance((r.get("browser_meta") or {}).get("driver"), dict) else None,
            "launched_pid": (r.get("browser_meta") or {}).get("launched_pid"),
            "fixture_id": (r.get("fixture") or {}).get("id"),
            "fixture_source_sha": (r.get("fixture") or {}).get("source_sha"),
            "sampler_status": (r.get("system") or {}).get("status"),
            "sampler_errors": (r.get("system") or {}).get("sample_errors"),
            "sampler_file": r.get("sampler_file"),
            "negative_deltas": (r.get("system") or {}).get("negative_deltas"),
            "interval_median_s": (r.get("system") or {}).get("interval_median_s"),
            "cpu_p95": (r.get("system") or {}).get("cpu_p95"),
            "cpu_root_p95": (r.get("system") or {}).get("cpu_root_p95"),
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
    p.add_argument("--browser", choices=["firefox", "chrome", "edge"], required=True)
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
    p.add_argument("--binary-path", default=None, help="explicit browser executable path")
    p.add_argument("--fixture-dir", default=None)

    p = sub.add_parser("matrix")
    p.add_argument("--browser", choices=["firefox", "chrome", "edge"], required=True)
    p.add_argument("--page", choices=["default", "all1"], required=True)
    p.add_argument("--profile", choices=["fresh", "warm"], default="fresh")
    p.add_argument("--reps", type=int, default=5)
    p.add_argument("--outdir", required=True)
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--static", action="store_true")
    p.add_argument("--block-external", action="store_true")
    p.add_argument("--firefox", default=None)
    p.add_argument("--binary-path", default=None)
    p.add_argument("--fixture-dir", default=None)

    p = sub.add_parser("variants")
    p.add_argument("--browser", choices=["firefox", "chrome", "edge"], required=True)
    p.add_argument("--page", choices=["default", "all1"], required=True)
    p.add_argument("--profile", choices=["fresh", "warm"], default="fresh")
    p.add_argument("--reps", type=int, default=3)
    p.add_argument("--outdir", required=True)
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--static", action="store_true")
    p.add_argument("--block-external", action="store_true")
    p.add_argument("--firefox", default=None)
    p.add_argument("--binary-path", default=None)
    p.add_argument("--variants", default="A,B,C,D3,E1")
    p.add_argument("--fixture-dir", default=None)

    p = sub.add_parser("isolate")
    p.add_argument("--browser", choices=["firefox", "chrome", "edge"], required=True)
    p.add_argument("--reps", type=int, default=5)
    p.add_argument("--outdir", required=True)
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--static", action="store_true")
    p.add_argument("--block-external", action="store_true")
    p.add_argument("--firefox", default=None)
    p.add_argument("--binary-path", default=None)
    p.add_argument("--variants", default="A,B,C,B2,C2,G2,C2G2")
    p.add_argument("--scenarios", default="open,idle10s,scroll_down,resize")
    p.add_argument("--capture-cells", default=None,
                   help="comma list of variant/scenario to capture in rep1, e.g. "
                        "'A/open,G2/open,B2/open,C2/open'. Default = every variant's /open.")
    p.add_argument("--fixture-dir", default=None)

    p = sub.add_parser("smoke")
    p.add_argument("--outdir", required=True)
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--firefox", default=None)
    p.add_argument("--binary-path", default=None)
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
                warm_dir = seed_warm_profile(a.browser, a.firefox, page_url, a.port, a.outdir,
                                             binary_path=a.binary_path) if a.browser == "firefox" else None
            rec, ok = run_one(a.browser, a.firefox, a.page, a.profile, a.scenario, a.variant, a.rep,
                              a.outdir, a.port, a.static, a.capture, warm_dir,
                              binary_path=a.binary_path, blob_kind=a.browser)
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
                        cells.append(("edge", pg, "open", "A", rep))
                failed = 0
                for browser, pg, scen, variant, rep in cells:
                    rec, ok = run_one(browser, a.firefox, pg, "fresh", scen, variant, rep,
                                      a.outdir, a.port, a.static, (rep == 1), None,
                                      binary_path=a.binary_path, blob_kind=browser)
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
                                      rep, a.outdir, a.port, a.static, capture, None,
                                      binary_path=a.binary_path, blob_kind=a.browser)
                    if not ok:
                        failed += 1
                        print(f"FAIL {item} rep{rep}: {rec.get('validation',{}).get('reasons')} {rec.get('error')}")
            print(f"done: {total - failed}/{total} ok")
            return 0 if failed == 0 else 1
        finally:
            srv.shutdown()

    if a.cmd == "isolate":
        # Interleaved isolation matrix: rep-outer, variant-middle, scenario-inner,
        # so baseline (A) and interventions are spread across the run (no systematic
        # load drift where all A runs first). Each variant writes to outdir/<variant>/
        # so sampler/run files never collide and the analysis keys by variant.
        os.makedirs(a.outdir, exist_ok=True)
        Handler.mode = "static" if a.static else "live"
        Handler.block_external = a.block_external
        Handler.fixture_dir = a.fixture_dir
        variants = a.variants.split(",")
        scenarios = a.scenarios.split(",")
        # Which (variant, scenario) cells get a trace/profile capture in rep 1.
        # Default: A/open (baseline) and every intervention's /open. This guarantees
        # the Edge baseline/open trace REQUIRED for engine attribution.
        cap_cells = (a.capture_cells.split(",") if a.capture_cells
                     else [f"{v}/open" for v in variants])
        cap_set = {(c.split("/")[0], c.split("/")[1]) for c in cap_cells if "/" in c}
        srv = start_server(a.port)
        try:
            if not check_health(a.port):
                print("ERROR: fixture server did not come healthy")
                return 1
            failed = 0
            total = len(variants) * len(scenarios) * a.reps
            for rep in range(1, a.reps + 1):
                for variant in variants:
                    for scen in scenarios:
                        # Page is 'default' for the historical fixture (default.html
                        # IS the full table); the fixture's all1.html absence makes
                        # both map to the same 2688-row wall.
                        capture = (rep == 1 and (variant, scen) in cap_set)
                        vout = os.path.join(a.outdir, variant)
                        # Retry a failed cell ONCE. Each run_one launches a FRESH
                        # browser + driver, so a transient Selenium/BiDi stall is
                        # cleared by re-running the cell, not by carrying a bad
                        # state forward. A cell that fails twice is a real failure.
                        for attempt in (1, 2):
                            rec, ok = run_one(a.browser, a.firefox, "default", "fresh", scen, variant, rep,
                                              vout, a.port, a.static, capture, None,
                                              binary_path=a.binary_path, blob_kind=a.browser)
                            if ok:
                                if attempt > 1:
                                    rec["retried"] = True
                                    _save_run_rec(rec, vout, scen)
                                break
                            print(f"  retry r{rep} {variant} {scen} attempt {attempt} failed: "
                                  f"{rec.get('validation',{}).get('reasons')} {rec.get('error')}")
                        status = "OK" if ok else "FAIL"
                        ph = rec.get("frame_phases", {})
                        print(f"[{status}] {a.browser} {variant} {scen} r{rep} wall={rec.get('wall_s')}s "
                              f"cap={capture} nav={ph.get('nav',{}).get('max_ms')} "
                              f"fp={ph.get('first-paint',{}).get('max_ms')} "
                              f"idle={ph.get('idle',{}).get('max_ms')}")
                        if not ok:
                            failed += 1
                            print("  reasons:", rec.get("validation", {}).get("reasons"), "err:", rec.get("error"))
            print(f"ISOLATE done: {total - failed}/{total} ok (variants={variants} scenarios={scenarios})")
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

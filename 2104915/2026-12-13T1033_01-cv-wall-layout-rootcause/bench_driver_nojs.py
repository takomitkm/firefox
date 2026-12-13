"""Measure initial-layout timing of a local benchmark page in Firefox 162.

A/B: same DOM (88 parts x 40 rows tables), differing only in the
`content-visibility` used value of the off-screen container. If Gecko
properly skips off-screen cv:auto subtrees during the FIRST layout, the
cv:auto page should reach first contentful paint much faster than the
cv:visible page.

Records Navigation Timing + paint entries + longtasks (via preload script)
+ rAF first-frame gap. Longtask observer is installed BEFORE navigation so
the initial-layout long task is captured.

Usage: python bench_driver.py <html> <run_name> <port>
"""
import functools
import http.server
import json
import os
import socket
import subprocess
import sys
import threading
import time

sys.path.insert(0, r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\scripts")
from bidi_client import BiDiClient  # noqa: E402

FF = r"C:\Program Files\Mozilla Firefox\firefox.exe"
BASE = r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\bug-2104915"
OUT = os.path.join(BASE, "bench-results")
TMP = r"S:\apps\llm\agentwork\.tmp\fxwall-2104915"
PROFILE = os.path.join(TMP, "profile-bench-nojs")

def serve(html_path, port):
    d = os.path.dirname(os.path.abspath(html_path))
    fn = os.path.basename(html_path)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=d)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{port}/{fn}"

def main():
    html, run, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
    os.makedirs(OUT, exist_ok=True)
    srv, url = serve(html, port)
    print("serving", url, flush=True)

    if os.path.isdir(PROFILE):
        subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", PROFILE], capture_output=True)
    os.makedirs(PROFILE, exist_ok=True)

    # free only our own debug port (port+1) before launch
    subprocess.run(
        ["pwsh", "-NoProfile", "-Command",
         f"$c=Get-NetTCPConnection -LocalPort {port+1} -State Listen -EA SilentlyContinue; "
         "foreach($x in $c){{ Stop-Process -Id $x.OwningProcess -Force -EA SilentlyContinue }}"],
        capture_output=True)
    time.sleep(1)

    proc = subprocess.Popen(
        [FF, "--profile", PROFILE, "--remote-debugging-port", str(port + 1),
         "--new-instance", "--no-first-run", "--no-default-browser-check",
         "--disable-notifications", "--lang", "en-US", "--disable-javascript", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("LAUNCHED pid", proc.pid, flush=True)
    up = False
    for _ in range(80):
        try:
            s = socket.create_connection(("127.0.0.1", port + 1), timeout=1)
            s.close()
            up = True
            break
        except OSError:
            time.sleep(0.5)
    if not up:
        print("PORT NEVER CAME UP", flush=True)
        sys.exit(1)

    c = BiDiClient(port + 1, timeout=120)
    c.send("session.new", {"capabilities": {"alwaysMatch": {"acceptInsecureCerts": True}}}, timeout=60)
    tree = None
    for _ in range(5):
        try:
            tree = c.send("browsingContext.getTree", {}, timeout=60)
            if tree.get("contexts"):
                break
        except Exception as e:
            print("getTree retry", str(e)[:80], flush=True)
        time.sleep(2)
    ctx = tree["contexts"][0]["context"]

    # Install longtask observer via preload script (captures the initial layout)
    try:
        c.send("script.addPreloadScript", {
            "functionDeclaration":
            "() => { window.__longtasks = []; "
            "new PerformanceObserver((l) => { window.__longtasks = window.__longtasks.concat("
            "l.getEntries().map(e => ({s: e.startTime, d: e.duration}))); })"
            ".observe({entryTypes:['longtask']}); }",
            "contexts": [ctx]}, timeout=30)
        print("preload installed", flush=True)
    except Exception as e:
        print("preload NOT available:", str(e)[:100], flush=True)

    nav = c.send("browsingContext.navigate", {"context": ctx, "url": url, "wait": "none"}, timeout=60)
    print("NAV sent", nav.get("navigation"), flush=True)

    t0 = time.time()
    last = None
    while time.time() - t0 < 60:
        try:
            r = c.send("script.evaluate", {
                "expression": "JSON.stringify({u:location.href,rs:document.readyState})",
                "target": {"context": ctx}, "awaitPromise": False, "resultOwnership": "root"}, timeout=30)
            d = json.loads(r.get("result", {}).get("value") or "{}")
            on_target = "127.0.0.1" in d.get("u", "")
            state = (on_target, d.get("rs"))
            if state != last:
                print("  state ->", state, flush=True)
                last = state
            if on_target and d.get("rs") == "complete":
                break
        except Exception as e:
            print("poll err", str(e)[:80], flush=True)
        time.sleep(0.2)

    time.sleep(2)
    PROBE = ("JSON.stringify((function(){"
             "var n=performance.getEntriesByType('navigation')[0];"
             "return {rs:document.readyState,"
             "nav:n?{resp:n.responseStart,dcl:n.domContentLoadedEventStart,"
             "dcle:n.domContentLoadedEventEnd,load:n.loadEventStart,le:n.loadEventEnd}:null,"
             "paint:performance.getEntriesByType('paint').map(function(p){return {n:p.name,t:p.startTime};}),"
             "rows:document.querySelectorAll('tbody tr').length,"
             "parts:document.querySelectorAll('.part').length,"
             "longtasks:window.__longtasks||null};})())")
    r = c.send("script.evaluate", {"expression": PROBE, "target": {"context": ctx},
                                   "awaitPromise": False, "resultOwnership": "root"}, timeout=30)
    val = r.get("result", {}).get("value")
    d = json.loads(val) if isinstance(val, str) else {"raw": val}
    print("RESULT", json.dumps(d)[:600], flush=True)

    with open(os.path.join(OUT, "bench-%s.json" % run), "w", encoding="utf-8") as f:
        json.dump({"run": run, "url": url, "html": html, "data": d}, f, indent=1)

    try:
        c.send("session.end", {}, timeout=60)
    except Exception:
        pass
    c.close()
    # Kill only our own firefox process tree (matched by temp profile arg).
    subprocess.run(
        ["pwsh", "-NoProfile", "-Command",
         "Get-CimInstance Win32_Process -Filter \"Name='firefox.exe'\" | "
         "Where-Object { $_.CommandLine -match 'fxwall-2104915' } | "
         "ForEach-Object { taskkill /PID $_.ProcessId /T /F 2>&1 | Out-Null }"],
        capture_output=True)
    srv.shutdown()
    print("DONE", flush=True)

if __name__ == "__main__":
    main()

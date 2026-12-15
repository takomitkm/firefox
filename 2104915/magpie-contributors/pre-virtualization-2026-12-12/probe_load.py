"""Quick standalone server for the historical fixture + Edge headless load check.

Not the harness; a smoke probe to confirm the 3.1 MB historical page loads and
renders (replay canvases created) before integrating --fixture-dir.
Stdlib + selenium (Edge CDP).
"""
import http.server
import json
import os
import threading
import time
import urllib.parse

FIX = r"S:\apps\llm\agentwork\.tmp\fontipc-2104915-repo\2104915\magpie-contributors\pre-virtualization-2026-12-12\fixture"
PORT = 8830

MIME = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml", ".png": "image/png",
}

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        p = urllib.parse.urlsplit(self.path).path
        # Map the historical page's referenced paths to fixture files.
        mapping = {
            "/docs/contributors": "default.html",
            "/wall.js": "wall.js",
            "/contributors-replay.js": "contributors-replay.js",
            "/docs.css": "docs.css",
            "/docs.js": "docs.js",
            "/omarchy.js": "omarchy.js",
            "/bird.js": "bird.js",
            "/contributors-music.js": "contributors-music.js",
            "/contributors/replay.json": os.path.join("contributors", "replay.json"),
            "/img/magpie-small.svg": "magpie-small.svg",
            "/favicon.png": "favicon.png",
            "/img/icon-256.png": os.path.join("img", "icon-256.png"),
            "/img/og.png": os.path.join("img", "og.png"),
        }
        rel = mapping.get(p)
        if rel is None:
            self.send_response(404); self.end_headers(); return
        full = os.path.join(FIX, rel.replace("/", os.sep))
        if not os.path.isfile(full):
            self.send_response(404); self.end_headers(); return
        body = open(full, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", MIME.get(os.path.splitext(full)[1].lower(), "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

def main():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    time.sleep(0.5)
    print(f"serving {FIX} on {PORT}")
    # Edge headless load
    from selenium import webdriver
    from selenium.webdriver.edge.options import Options
    from selenium.webdriver.edge.service import Service as Svc
    opts = Options()
    opts.binary_location = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1280,942")
    d = webdriver.Edge(options=opts, service=Svc())
    try:
        d.get(f"http://127.0.0.1:{PORT}/docs/contributors")
        time.sleep(6)
        m = d.execute_script(
            "return {ready:document.readyState, title:document.title,"
            " cwWrap:!!document.querySelector('.cw-wrap'),"
            " rows:document.querySelectorAll('.cw-who').length,"
            " parts:document.querySelectorAll('.cw-part').length,"
            " canvases:document.querySelectorAll('canvas').length,"
            " details:document.querySelectorAll('details').length,"
            " bodyH:document.documentElement.scrollHeight,"
            " replayVisible:!document.getElementById('replay').hidden,"
            " err:window.__diagErr||null};")
        print("LOAD:", json.dumps(m, indent=1))
    finally:
        d.quit()
        srv.shutdown()

if __name__ == "__main__":
    main()

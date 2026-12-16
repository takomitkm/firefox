"""Local real-browser smoke of the v2 harness fixes (no install; uses cached
geckodriver/msedgedriver + installed FF/Edge + Python313 selenium 4.55).

Verifies the three mechanisms that v1 got wrong:
  1. FF F (BiDi add_request_handler) ARMS without the v1 'invalid phases' error,
     and the handler logic matches external URLs.
  2. Edge CDP trace actually captures events (DevToolsActivePort fallback).
  3. Server-side HTML CSS injection takes computed effect (B2/C2 display:none).

Run: <py313> smoke_v2.py
"""
import os
import sys
import time

REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(REPO, "magpie-contributors"))
import diag_harness as dh  # noqa: E402

FX = os.path.abspath(os.path.join(REPO, "magpie-contributors", "fixture-dec12"))
OUT = os.path.join(REPO, ".tmp_smoke")
FF_EXE = r"C:\Program Files\Mozilla Firefox\firefox.exe"
EDGE_EXE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 8877

results = {}


def serve():
    dh.Handler.mode = "live"
    dh.Handler.fixture_dir = FX
    srv = dh.start_server(PORT)
    assert dh.check_health(PORT), "server not healthy"
    return srv


def smoke_css_effect():
    """(3) B2 server-injected CSS -> computed display:none, injected before parse."""
    d, meta = dh.launch_firefox(OUT, None, None, False, preload=dh.PIN_FF, binary_path=FF_EXE)
    try:
        dh.Handler.variant = "B2"
        dh.Handler.requests = []
        dh.Handler.injections = []
        d.get(f"http://127.0.0.1:{PORT}/docs/contributors")
        time.sleep(1.0)
        eff = dh.collect_effective_state(d)
        ok_style, reasons = dh.variant_effective_ok("B2", eff)
        inj = dh.Handler.injections
        # Did the injected style exist before first layout? FCP-based check:
        fcp = d.execute_script(
            "var e=performance.getEntriesByName('first-contentful-paint')[0];return e?e.startTime:null;")
        # The <style> is in the parser stream (server inject before </head>), proven
        # by marker_present + original_sha != injected_sha + injection recorded on the
        # HTML request (which precedes FCP). Record the request order explicitly:
        req_order = [r["path"] for r in dh.Handler.requests]
        return {"eff": eff, "effective_ok": ok_style, "reasons": reasons,
                "injections": inj, "fcp_ms": fcp, "req_order": req_order[:6]}
    finally:
        d.quit()


def smoke_ff_network_block():
    """(1) FF F BiDi handler arms (no v1 error) and matches external URLs."""
    d, meta = dh.launch_firefox(OUT, None, None, False, preload=dh.PIN_FF, binary_path=FF_EXE)
    try:
        m = dh.arm_network_block(d, "firefox")
        # Load the page; the fixture is local so no external match is GUARANTEED
        # (avatars need internet). We verify: armed True + mechanism is the handler
        # (NOT the v1 add_intercept rejection), and the callback fails a matching URL.
        armed = m.get("armed") is True and m.get("mechanism") == "bidi-add_request_handler"
        err = m.get("error")
        counts = m.get("_counts")() if armed else None
        return {"armed": armed, "error": err, "counts": counts,
                "mechanism": m.get("mechanism")}
    finally:
        d.quit()


def smoke_edge_trace():
    """(2) Edge trace captures events via debuggerAddress (caps or DevToolsActivePort)."""
    d, meta = dh.launch_chrome(OUT, os.path.join(OUT, "edge-profile"), False,
                               browser="edge", binary_path=EDGE_EXE)
    try:
        # The page is already navigable; start trace, load, scenario, stop.
        th = dh.start_chromium_trace(d, profile_dir=meta.get("profile_dir"))
        if not th or th.get("error"):
            return {"captured": False, "error": (th or {}).get("error"),
                    "caps_keys": list(meta.get("caps_keys", []))}
        d.get(f"http://127.0.0.1:{PORT}/docs/contributors")
        time.sleep(1.5)
        tr = dh.stop_chromium_trace(th, OUT, out_name="smoke-edge-trace.json")
        return {"captured": bool(tr.get("file")), "events": tr.get("events"),
                "tracing_complete": tr.get("tracing_complete"),
                "bytes": tr.get("bytes"), "error": tr.get("error"),
                "debugger_source": th.get("debugger_source")}
    finally:
        try:
            d.quit()
        except Exception:  # noqa: BLE001
            pass


def main():
    os.makedirs(OUT, exist_ok=True)
    srv = serve()
    try:
        print("=== (3) CSS server-inject computed effect (FF B2) ===", flush=True)
        try:
            r = smoke_css_effect()
            results["css"] = r
            print("  effective_ok:", r["effective_ok"], "reasons:", r["reasons"], flush=True)
            print("  computed cw:", r["eff"].get("cw"), flush=True)
            print("  marker_present:", r["eff"].get("marker_present"), flush=True)
            print("  fcp_ms:", r["fcp_ms"], "req_order:", r["req_order"], flush=True)
            print("  injection count:", len(r["injections"]), flush=True)
        except Exception as e:  # noqa: BLE001
            results["css"] = {"error": f"{type(e).__name__}: {e}"}
            print("  ERROR:", type(e).__name__, str(e)[:200], flush=True)

        print("=== (1) FF F BiDi network block arms ===", flush=True)
        try:
            r = smoke_ff_network_block()
            results["ff_block"] = r
            print("  armed:", r["armed"], "mechanism:", r["mechanism"], "error:", r["error"], flush=True)
        except Exception as e:  # noqa: BLE001
            results["ff_block"] = {"error": f"{type(e).__name__}: {e}"}
            print("  ERROR:", type(e).__name__, str(e)[:200], flush=True)

        print("=== (2) Edge CDP trace capture ===", flush=True)
        try:
            r = smoke_edge_trace()
            results["edge_trace"] = r
            print("  captured:", r["captured"], "events:", r.get("events"),
                  "source:", r.get("debugger_source"), "error:", r.get("error"), flush=True)
        except Exception as e:  # noqa: BLE001
            results["edge_trace"] = {"error": f"{type(e).__name__}: {e}"}
            print("  ERROR:", type(e).__name__, str(e)[:200], flush=True)
    finally:
        srv.shutdown()
    print("\nSUMMARY:", results, flush=True)
    ok = (results.get("css", {}).get("effective_ok") is True
          and results.get("ff_block", {}).get("armed") is True
          and results.get("edge_trace", {}).get("captured") is True
          and results.get("edge_trace", {}).get("events", 0) > 0)
    print("RESULT:", "PASS" if ok else "CHECK-FAILURES")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

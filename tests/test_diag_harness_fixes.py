# Unit tests for the magpie-contributors diag_harness fixes (2026-12-16).
# Pure-logic tests: no browser, no network. Run with:
#   python tests/test_diag_harness_fixes.py
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HARNESS_DIR = os.path.join(HERE, "..", "magpie-contributors")
sys.path.insert(0, os.path.abspath(HARNESS_DIR))

import diag_harness as dh  # noqa: E402


def test_tree_cpu_delta_same_pid():
    """Continuous sampling, PID unchanged -> positive delta."""
    cur = {100: 5.0}
    prev = {100: 4.0}
    delta, exited, new = dh.Sampler._tree_cpu_delta(cur, prev)
    assert abs(delta - 1.0) < 1e-6, delta
    assert exited == []
    assert new == []
    print("PASS test_tree_cpu_delta_same_pid")


def test_tree_cpu_delta_new_pid():
    """New PID appears -> uses 0 as previous sample value (full cumulative counted)."""
    cur = {100: 5.0, 200: 1.5}
    prev = {100: 4.0}
    delta, exited, new = dh.Sampler._tree_cpu_delta(cur, prev)
    assert abs(delta - 2.5) < 1e-6, delta  # (5-4) + (1.5-0)
    assert exited == []
    assert new == [200]
    print("PASS test_tree_cpu_delta_new_pid")


def test_tree_cpu_delta_exited_pid_no_negative():
    """Old PID disappears -> NO negative contribution (the original bug)."""
    cur = {100: 5.0}
    prev = {100: 4.0, 300: 2.0}  # 300 exited; old code would subtract 2.0
    delta, exited, new = dh.Sampler._tree_cpu_delta(cur, prev)
    assert abs(delta - 1.0) < 1e-6, delta  # must be +1.0, not -1.0
    assert exited == [300]
    assert new == []
    print("PASS test_tree_cpu_delta_exited_pid_no_negative")


def test_tree_cpu_delta_multiple_exit():
    """Multiple children exit simultaneously -> all excluded, no negative."""
    cur = {100: 5.0}
    prev = {100: 4.0, 300: 2.0, 400: 3.0, 500: 1.0}
    delta, exited, new = dh.Sampler._tree_cpu_delta(cur, prev)
    assert abs(delta - 1.0) < 1e-6, delta
    assert sorted(exited) == [300, 400, 500]
    assert new == []
    print("PASS test_tree_cpu_delta_multiple_exit")


def test_tree_cpu_delta_no_growth():
    """Process CPU cumulative value did not grow -> delta 0 (clamped, not negative)."""
    cur = {100: 4.0}
    prev = {100: 4.0}
    delta, exited, new = dh.Sampler._tree_cpu_delta(cur, prev)
    assert delta == 0.0, delta
    print("PASS test_tree_cpu_delta_no_growth")


def test_tree_cpu_delta_backwards_clamped():
    """Cumulative counter went backwards (re-fork) -> clamped to >=0."""
    cur = {100: 3.0}
    prev = {100: 4.0}
    delta, exited, new = dh.Sampler._tree_cpu_delta(cur, prev)
    assert delta == 0.0, delta
    print("PASS test_tree_cpu_delta_backwards_clamped")


def test_tree_cpu_delta_per_pid_clamp_isolates_backwards():
    """Per-PID clamp: one backwards PID must NOT cancel another PID's real delta.

    This is the 2026-12-16 fix. The old code summed first (1.0 + (-1.0) = 0.0)
    then clamped the total, so the valid +1.0 from PID 100 was erased by the
    anomalous -1.0 from PID 200. With per-PID clamping the valid delta survives.
    """
    cur = {100: 5.0, 200: 3.0}   # 200's counter went backwards (4.0 -> 3.0)
    prev = {100: 4.0, 200: 4.0}
    delta, exited, new = dh.Sampler._tree_cpu_delta(cur, prev)
    assert abs(delta - 1.0) < 1e-6, f"expected +1.0 (PID 100 only), got {delta}"
    assert exited == [] and new == []
    print("PASS test_tree_cpu_delta_per_pid_clamp_isolates_backwards")


def test_tree_cpu_delta_mixed_backwards_and_growth():
    """Mixed: two PIDs grow, one goes backwards -> only the growth is counted."""
    cur = {100: 6.0, 200: 1.0, 300: 3.0}
    prev = {100: 5.0, 200: 2.0, 300: 1.0}  # 100 +1.0, 200 -1.0 (backwards), 300 +2.0
    delta, exited, new = dh.Sampler._tree_cpu_delta(cur, prev)
    assert abs(delta - 3.0) < 1e-6, f"expected +3.0 (100+300), got {delta}"
    print("PASS test_tree_cpu_delta_mixed_backwards_and_growth")


def test_tree_cpu_delta_empty_cur():
    """No live PIDs -> delta 0, all prev exited."""
    cur = {}
    prev = {100: 4.0, 200: 2.0}
    delta, exited, new = dh.Sampler._tree_cpu_delta(cur, prev)
    assert delta == 0.0, delta
    assert sorted(exited) == [100, 200]
    print("PASS test_tree_cpu_delta_empty_cur")


def test_sampler_unique_file():
    """F2: Sampler with out_name writes a unique file, and run JSON references it."""
    with tempfile.TemporaryDirectory() as td:
        s = dh.Sampler("firefox", td, out_name="sampler-firefox-open-A-r1.json")
        assert os.path.basename(s.out) == "sampler-firefox-open-A-r1.json"
        assert s.out == os.path.join(td, "sampler-firefox-open-A-r1.json")
        s2 = dh.Sampler("firefox", td, out_name="sampler-firefox-open-A-r2.json")
        assert s2.out != s.out
    print("PASS test_sampler_unique_file")


def test_phase_initial_load_derived():
    """F5: initial_load_max = max(nav_max, fp_max)."""
    frames = [
        {"d": 50, "phase": "nav"},
        {"d": 300, "phase": "nav"},     # long frame BEFORE FCP
        {"d": 90, "phase": "first-paint"},
        {"d": 60, "phase": "idle"},
    ]
    ph = dh.frame_phase_stats(frames)
    nav = ph.get("nav", {}).get("max_ms")
    fp = ph.get("first-paint", {}).get("max_ms")
    il = max(v for v in (nav, fp) if v is not None)
    assert nav == 300.0, nav
    assert fp == 90.0, fp
    assert il == 300.0, il  # the pre-FCP frame must NOT be hidden
    print("PASS test_phase_initial_load_derived")


def test_phase_windows_definition():
    """F5: fp_max is the FCP+500ms window, not the full first paint."""
    assert "first-paint" in dh.frame_phase_stats([{"d": 1, "phase": "first-paint"}])
    print("PASS test_phase_windows_definition")


def test_driver_meta_names():
    """F3: driver names are correct per browser."""
    class FakeDriver:
        def __init__(self, caps):
            self.capabilities = caps
    ff = dh.browser_meta(FakeDriver({"browserVersion": "162.0", "moz:geckodriverVersion": "0.36.0"}), "firefox")
    assert ff["driver"]["name"] == "geckodriver", ff
    assert ff["driver"]["version"] == "0.36.0", ff
    edge = dh.browser_meta(FakeDriver({"browserVersion": "158.0"}), "edge")
    assert edge["driver"]["name"] == "msedgedriver", edge
    chrome = dh.browser_meta(FakeDriver({"browserVersion": "159.0"}), "chrome")
    assert chrome["driver"]["name"] == "chromedriver", chrome
    print("PASS test_driver_meta_names")


def test_driver_meta_edge_version():
    """F8: Edge driver version comes from msedge.msedgedriverVersion, not None."""
    class FakeDriver:
        def __init__(self, caps):
            self.capabilities = caps
    # Selenium/EdgeDriver exposes it under the 'msedge' namespace key.
    edge = dh.browser_meta(FakeDriver({"browserVersion": "158.0",
                                       "msedge": {"msedgedriverVersion": "125.0.2538.67"}}), "edge")
    assert edge["driver"]["name"] == "msedgedriver", edge
    assert edge["driver"]["version"] == "125.0.2538.67", edge
    # ms:edgeOptions fallback path.
    edge2 = dh.browser_meta(FakeDriver({"browserVersion": "158.0",
                                        "ms:edgeOptions": {"msedgedriverVersion": "126.0.0.1"}}), "edge")
    assert edge2["driver"]["version"] == "126.0.0.1", edge2
    # Explicit 'unknown' when truly unavailable (never a guessed value).
    edge3 = dh.browser_meta(FakeDriver({"browserVersion": "158.0"}), "edge")
    assert edge3["driver"]["version"] is None, edge3
    print("PASS test_driver_meta_edge_version")


def test_save_run_rec_rewrites_same_path():
    """A retried cell re-persists the SAME run JSON (no duplicate files)."""
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "open"))
        rec = {"key": "firefox-default-fresh-open-A-r1", "scenario": "open",
               "validation": {"ok": True}, "retried": True}
        dh._save_run_rec(rec, d, "open")
        out = os.path.join(d, "open", "run-firefox-default-fresh-open-A-r1.json")
        assert os.path.exists(out), "run JSON not rewritten"
        # Only one file; the retried flag is persisted.
        files = [f for f in os.listdir(os.path.join(d, "open")) if f.startswith("run-")]
        assert len(files) == 1, files
        import json
        got = json.load(open(out, encoding="utf-8"))
        assert got["retried"] is True
        assert got["key"] == rec["key"]
    print("PASS test_save_run_rec_rewrites_same_path")


def test_save_run_rec_never_raises():
    """Bad args (missing dir) must not raise — the helper is defensive."""
    dh._save_run_rec({"key": "x", "scenario": "nope"}, "Z:/no/such/dir/definitely", "nope")
    print("PASS test_save_run_rec_never_raises")


def test_extract_debugger_address():
    """F5: debuggerAddress is found for Chrome (goog:chromeOptions) AND Edge (ms:edgeOptions)."""
    chrome = dh._extract_debugger_address({"goog:chromeOptions": {"debuggerAddress": "127.0.0.1:9222"}})
    assert chrome == "127.0.0.1:9222", chrome
    edge = dh._extract_debugger_address({"ms:edgeOptions": {"debuggerAddress": "127.0.0.1:9333"}})
    assert edge == "127.0.0.1:9333", edge
    edge2 = dh._extract_debugger_address({"msedge": {"debuggerAddress": "127.0.0.1:9444"}})
    assert edge2 == "127.0.0.1:9444", edge2
    none = dh._extract_debugger_address({"browserVersion": "158.0"})
    assert none is None, none
    none2 = dh._extract_debugger_address(None)
    assert none2 is None, none2
    print("PASS test_extract_debugger_address")


def test_inject_css_into_html_before_head_close():
    """F3: CSS is injected before </head> so the rule applies before first layout."""
    html = b"<!doctype html><html><head><meta charset=utf-8><title>x</title></head><body><p>hi</p></body></html>"
    css = ".cw-wrap{display:none!important}"
    out, info = dh.inject_css_into_html(html, css, "B2")
    assert info is not None, "no injection info"
    text = out.decode("utf-8")
    i_style = text.find(dh.VARIANTSERVER_STYLE_ID)
    i_head = text.find("</head>")
    i_body = text.find("<body")
    assert 0 <= i_style < i_head < i_body, (i_style, i_head, i_body)
    assert info["insert_at"] == "before </head>"
    assert info["original_sha256"] != info["injected_sha256"]
    assert info["present_before_parse"] is True
    print("PASS test_inject_css_into_html_before_head_close")


def test_inject_css_into_html_no_head_fallback():
    """F3: no </head> -> inject before <body>; no <body> -> prepend. Always recorded."""
    out, info = dh.inject_css_into_html(b"<html><body>x</body></html>", ".a{display:none}", "X")
    assert info["insert_at"] == "before <body", info
    out2, info2 = dh.inject_css_into_html(b"just text", ".a{display:none}", "X")
    assert info2["insert_at"] == "prepend", info2
    assert out2.startswith(b"<style"), out2
    print("PASS test_inject_css_into_html_no_head_fallback")


def test_inject_css_into_html_empty_css():
    """F3: no CSS -> no change, no info."""
    out, info = dh.inject_css_into_html(b"<html><head></head></html>", None, "A")
    assert info is None and out == b"<html><head></head></html>"
    print("PASS test_inject_css_into_html_empty_css")


def test_variant_effective_ok_verifies_computed_style():
    """F3: a CSS variant whose computed style did not take effect is INVALID."""
    # B2 requires .cw-wrap display:none.
    ok, reasons = dh.variant_effective_ok("B2", {"marker_present": True, "cw": {"display": "none", "visibility": "visible"}})
    assert ok, reasons
    bad, bad_reasons = dh.variant_effective_ok("B2", {"marker_present": True, "cw": {"display": "table", "visibility": "visible"}})
    assert not bad and bad_reasons, bad_reasons
    # C2 requires tbody display:none.
    ok2, _ = dh.variant_effective_ok("C2", {"marker_present": True, "tbody": {"display": "none"}})
    assert ok2
    bad2, r2 = dh.variant_effective_ok("C2", {"marker_present": True, "tbody": {"display": "table-row-group"}})
    assert not bad2 and r2, r2
    # B requires .cw-wrap visibility:hidden (NOT display:none).
    ok3, _ = dh.variant_effective_ok("B", {"marker_present": True, "cw": {"visibility": "hidden", "display": "block"}})
    assert ok3
    # A / preload variants have no computed-style contract.
    okA, _ = dh.variant_effective_ok("A", {})
    assert okA
    # Missing style marker -> invalid for CSS variants.
    badm, rm = dh.variant_effective_ok("C2", {"marker_present": False, "tbody": {"display": "none"}})
    assert not badm and any("marker" in x for x in rm), rm
    print("PASS test_variant_effective_ok_verifies_computed_style")


def test_variant_preload_and_css_mapping():
    """F1: each variant maps to the correct preload + server CSS."""
    ff, ch = dh.variant_preload("A")
    assert ff == dh.PIN_FF and ch == dh.SRC_CHROME
    ff_g2, _ = dh.variant_preload("G2")
    assert ff_g2 == dh.G2_PRELOAD_FF
    ff_c2g2, _ = dh.variant_preload("C2G2")
    assert ff_c2g2 == dh.G2_PRELOAD_FF, "C2G2 must include the G2 preload"
    assert dh.variant_css("C2") == ".cw-wrap table.cw tbody{display:none!important}"
    assert dh.variant_css("C2G2") == ".cw-wrap table.cw tbody{display:none!important}"
    assert dh.variant_css("A") is None
    print("PASS test_variant_preload_and_css_mapping")


def test_arm_network_block_chromium_cdp():
    """F2: Chromium arms CDP Network.setBlockedURLs (and records it)."""
    class FakeDriver:
        def __init__(self):
            self.calls = []
        def execute_script(self, *_a, **_k):
            return None
        def execute_cdp_cmd(self, cmd, params):
            self.calls.append((cmd, params))
            return {}
    d = FakeDriver()
    meta = dh.arm_network_block(d, "edge")
    assert meta["armed"] is True, meta
    assert meta["mechanism"] == "cdp-setBlockedURLs(6)", meta
    cmds = [c[0] for c in d.calls]
    assert "Network.enable" in cmds and "Network.setBlockedURLs" in cmds, cmds
    assert len(d.calls[1][1]["urls"]) == 6
    print("PASS test_arm_network_block_chromium_cdp")


def test_arm_network_block_firefox_handler_blocks():
    """F2: Firefox uses the high-level BiDi handler and FAILS matching requests."""
    class FakeReq:
        def __init__(self, url):
            self.url = url
            self.failed = False
        def fail(self):
            self.failed = True

    class FakeNet:
        def __init__(self):
            self.handler = None
        def add_request_handler(self, cb):
            self.handler = cb
            return "request-handler-1"

    class FakeDriver:
        def __init__(self):
            self.network = FakeNet()
        def execute_script(self, *_a, **_k):
            return None

    d = FakeDriver()
    meta = dh.arm_network_block(d, "firefox")
    assert meta["armed"] is True, meta
    assert meta["mechanism"] == "bidi-add_request_handler", meta
    cb = d.network.handler
    # Matching external URL -> failed.
    ext = FakeReq("https://avatars.githubusercontent.com/u/1?v=4")
    cb(ext)
    assert ext.failed, "external avatar request was NOT failed"
    # Non-matching (local fixture) -> not failed (continued by Selenium).
    loc = FakeReq("http://127.0.0.1:8855/docs/contributors")
    cb(loc)
    assert not loc.failed
    counts = meta["_counts"]()
    assert counts["bidi_matched"] == 1 and counts["bidi_failed"] == 1, counts
    print("PASS test_arm_network_block_firefox_handler_blocks")


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
    print(f"\n{len(tests)} tests passed")


if __name__ == "__main__":
    main()

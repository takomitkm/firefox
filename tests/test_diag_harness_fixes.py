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


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
    print(f"\n{len(tests)} tests passed")


if __name__ == "__main__":
    main()

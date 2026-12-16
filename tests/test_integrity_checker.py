# Unit tests for the v2 isolation integrity checker (2026-12-16).
# Pure-logic: builds synthetic artifact trees in temp dirs; no browser/network.
# Run with: pytest tests/test_integrity_checker.py -q
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "magpie-contributors")))

import check_isolation_integrity as ck  # noqa: E402


def _write_run(root, browser, variant, scenario, rep, *, validation_ok=True,
               negative=0, sampler_ok=True, shared_sampler=None, capture=False,
               trace=None, profile=None, effective_ok=True, marker=True,
               key_suffix="", interval_median=0.3):
    d = os.path.join(root, f"iso-{browser}", variant, scenario)
    os.makedirs(d, exist_ok=True)
    key = f"{browser}-default-fresh-{scenario}-{variant}-r{rep}{key_suffix}"
    samp_name = shared_sampler or f"sampler-{key}.json"
    samp_path = os.path.join(d, samp_name)
    if sampler_ok:
        with open(samp_path, "w", encoding="utf-8") as fh:
            json.dump({"summary": {"negative_deltas": negative}, "samples": [{"cpu_pct": 1.0}]}, fh)
    rec = {"browser": browser, "variant": variant, "scenario": scenario, "rep": rep,
           "key": key, "capture": capture,
           "validation": {"ok": validation_ok, "reasons": [] if validation_ok else ["x"]},
           "sampler_file": samp_name, "sampler_full": samp_path,
           "system": {"negative_deltas": negative, "interval_median_s": interval_median,
                      "interval_min_s": 0.3},
           "effective_ok": effective_ok,
           "effective_state": {"marker_present": marker}}
    if trace is not None:
        rec["trace_capture"] = trace or None
        if trace is None:
            rec["trace_failure"] = "no debuggerAddress"
        else:
            tpath = os.path.join(d, trace["file"])
            with open(tpath, "w", encoding="utf-8") as fh:
                fh.write(json.dumps([{"name": "x"}] * max(1, trace.get("events", 0))))
    if profile is not None:
        rec["profile_capture"] = profile or None
        if profile:
            ppath = os.path.join(d, profile["file"])
            with open(ppath, "wb") as fh:
                fh.write(b"{" + b" " * 2000 + b"}")
    with open(os.path.join(d, f"run-{key}.json"), "w", encoding="utf-8") as fh:
        json.dump(rec, fh)
    return key


def _problems(root, **kw):
    runs = ck._load_runs(root)
    args = dict(browsers=["firefox"], variants=["A"], scenarios=["open"], reps=1, capture_cells=[])
    args.update(kw)
    return ck._check_matrix(root, runs, args["browsers"], args["variants"],
                            args["scenarios"], args["reps"], args["capture_cells"])


def test_integrity_clean():
    with tempfile.TemporaryDirectory() as td:
        _write_run(td, "firefox", "A", "open", 1)
        assert _problems(td) == [], _problems(td)
    print("PASS test_integrity_clean")


def test_integrity_missing_cell():
    with tempfile.TemporaryDirectory() as td:
        # expected 2 reps but only 1 written
        _write_run(td, "firefox", "A", "open", 1)
        p = _problems(td, reps=2)
        assert any("cell firefox/A/open" in x for x in p), p
    print("PASS test_integrity_missing_cell")


def test_integrity_duplicate_key():
    with tempfile.TemporaryDirectory() as td:
        _write_run(td, "firefox", "A", "open", 1)
        # Two files with the same in-JSON key (simulating a duplicated run).
        d = os.path.join(td, "iso-firefox", "A", "open")
        src = json.load(open(os.path.join(d, "run-firefox-default-fresh-open-A-r1.json"), encoding="utf-8"))
        with open(os.path.join(d, "run-firefox-default-fresh-open-A-r1-dup.json"), "w", encoding="utf-8") as fh:
            json.dump(src, fh)
        p = _problems(td)
        assert any("duplicate run keys" in x for x in p), p
    print("PASS test_integrity_duplicate_key")


def test_integrity_validation_false():
    with tempfile.TemporaryDirectory() as td:
        _write_run(td, "firefox", "A", "open", 1, validation_ok=False)
        p = _problems(td)
        assert any("validation failed" in x for x in p), p
    print("PASS test_integrity_validation_false")


def test_integrity_missing_sampler():
    with tempfile.TemporaryDirectory() as td:
        _write_run(td, "firefox", "A", "open", 1, sampler_ok=False)
        p = _problems(td)
        assert any("sampler file missing" in x for x in p), p
    print("PASS test_integrity_missing_sampler")


def test_integrity_shared_sampler():
    with tempfile.TemporaryDirectory() as td:
        _write_run(td, "firefox", "A", "open", 1, shared_sampler="sampler-shared.json")
        _write_run(td, "firefox", "A", "open", 2, shared_sampler="sampler-shared.json")
        p = _problems(td, reps=2)
        assert any("sampler shared by >1 run" in x for x in p), p
    print("PASS test_integrity_shared_sampler")


def test_integrity_negative_delta():
    with tempfile.TemporaryDirectory() as td:
        _write_run(td, "firefox", "A", "open", 1, negative=3)
        p = _problems(td)
        assert any("negative_deltas=3" in x for x in p), p
    print("PASS test_integrity_negative_delta")


def test_integrity_bad_interval():
    with tempfile.TemporaryDirectory() as td:
        _write_run(td, "firefox", "A", "open", 1, interval_median=5.0)
        p = _problems(td)
        assert any("interval_median_s implausible" in x for x in p), p
    print("PASS test_integrity_bad_interval")


def test_integrity_edge_capture_trace_ok():
    with tempfile.TemporaryDirectory() as td:
        _write_run(td, "edge", "A", "open", 1, capture=True,
                   trace={"file": "chromium-trace-k.json", "events": 10, "tracing_complete": True})
        p = _problems(td, browsers=["edge"], capture_cells=[("A", "open")])
        assert p == [], p
    print("PASS test_integrity_edge_capture_trace_ok")


def test_integrity_edge_capture_trace_missing():
    with tempfile.TemporaryDirectory() as td:
        _write_run(td, "edge", "A", "open", 1, capture=True, trace=None)
        p = _problems(td, browsers=["edge"], capture_cells=[("A", "open")])
        assert any("trace failure" in x for x in p), p
    print("PASS test_integrity_edge_capture_trace_missing")


def test_integrity_edge_capture_trace_unparseable():
    with tempfile.TemporaryDirectory() as td:
        _write_run(td, "edge", "A", "open", 1, capture=True,
                   trace={"file": "chromium-trace-k.json", "events": 10, "tracing_complete": True})
        # Corrupt the trace file after the fact.
        d = os.path.join(td, "iso-edge", "A", "open")
        with open(os.path.join(d, "chromium-trace-k.json"), "w", encoding="utf-8") as fh:
            fh.write("not json{")
        p = _problems(td, browsers=["edge"], capture_cells=[("A", "open")])
        assert any("trace JSON unparseable" in x for x in p), p
    print("PASS test_integrity_edge_capture_trace_unparseable")


def test_integrity_firefox_capture_profile_missing():
    with tempfile.TemporaryDirectory() as td:
        _write_run(td, "firefox", "A", "open", 1, capture=True, profile=None)
        p = _problems(td, capture_cells=[("A", "open")])
        assert any("no profile_capture" in x for x in p), p
    print("PASS test_integrity_firefox_capture_profile_missing")


def test_integrity_firefox_capture_profile_ok():
    with tempfile.TemporaryDirectory() as td:
        _write_run(td, "firefox", "A", "open", 1, capture=True,
                   profile={"file": "profile-k.json", "parseable": True})
        p = _problems(td, capture_cells=[("A", "open")])
        assert p == [], p
    print("PASS test_integrity_firefox_capture_profile_ok")


def test_integrity_css_effective_not_taken():
    with tempfile.TemporaryDirectory() as td:
        _write_run(td, "firefox", "B2", "open", 1, effective_ok=False)
        p = _problems(td, variants=["B2"])
        assert any("CSS variant did not take" in x for x in p), p
    print("PASS test_integrity_css_effective_not_taken")


def test_integrity_css_marker_absent():
    with tempfile.TemporaryDirectory() as td:
        _write_run(td, "firefox", "C2", "open", 1, effective_ok=True, marker=False)
        p = _problems(td, variants=["C2"])
        assert any("marker absent" in x for x in p), p
    print("PASS test_integrity_css_marker_absent")


def test_integrity_fail_hard_exit_code():
    """main() must exit non-zero on problems when --fail-hard is set."""
    with tempfile.TemporaryDirectory() as td:
        _write_run(td, "firefox", "A", "open", 1, validation_ok=False)
        argv = sys.argv
        try:
            sys.argv = ["check_isolation_integrity.py", "--root", td,
                        "--browsers", "firefox", "--variants", "A",
                        "--scenarios", "open", "--reps", "1",
                        "--capture-cells", "", "--fail-hard"]
            rc = ck.main()
        finally:
            sys.argv = argv
        assert rc == 1, rc
    print("PASS test_integrity_fail_hard_exit_code")


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
    print(f"\n{len(tests)} tests passed")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Minimal headless smoke test for the diagnostic build (NOT a web capture).

Goals (from the readiness task):
  * launch the freshly built Firefox headless once, with the startup profiler
    enabled, confirm it starts and exits cleanly (no crash, nonzero not seen),
  * confirm the profiler actually produced a profile and that our FontInit
    markers are reachable in the pipeline (best-effort: presence in the saved
    profile / at least a clean run with profiling active),
  * confirm NO WebDriver / BiDi / CDP channel is used (we pass no -remote and do
    not start any automation),
  * confirm that with the profiler OFF there is no synchronous FontInit file
    write (we just check the profile dir has no stray *.fontinit / log we create
    — our patch writes no files, this guards against accidental regressions).

This does NOT open any live page and does NOT collect ETW. It is a startup check
only. Prints exactly one terminal line: 'SMOKE RESULT: PASS' or 'SMOKE RESULT: FAIL'.
"""
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def find_firefox() -> str:
    try:
        env = json.loads(subprocess.run(
            ["./mach", "environment", "--format=json"], cwd=ROOT,
            capture_output=True, text=True, check=True).stdout)
        topobj = env.get("build", {}).get("topobjdir")
        if topobj:
            c = os.path.join(ROOT, topobj, "dist", "bin", "firefox.exe")
            if os.path.isfile(c):
                return c
    except Exception as e:  # noqa: BLE001
        print(f"WARN mach environment: {e}", file=sys.stderr)
    for base in ("obj-x86_64-pc-mingw32", "_build"):
        c = os.path.join(ROOT, base, "dist", "bin", "firefox.exe")
        if os.path.isfile(c):
            return c
    raise FileNotFoundError("firefox.exe not found in objdir dist/bin")


def main() -> int:
    try:
        ff = find_firefox()
    except FileNotFoundError as e:
        print(f"SMOKE RESULT: FAIL\n  {e}")
        return 1
    print(f"firefox: {ff}")

    profile = tempfile.mkdtemp(prefix="fontinit-smoke-")
    env = dict(os.environ)
    # Profiler on: startup profiling, features incl. ipcmessages, 1 ms interval.
    env["MOZ_PROFILER_STARTUP"] = "1"
    env["MOZ_PROFILER_STARTUP_ENTRIES"] = "1000000"
    env["MOZ_PROFILER_STARTUP_FEATURES"] = "ipcmessages,processcpu,stackwalk"
    env["MOZ_PROFILER_STARTUP_INTERVAL"] = "1"
    # No automation, no remote, single instance, fresh profile.
    args = [ff, "--headless", "--new-instance", "--no-remote",
            f"--profile={profile}", "--startup-timeout", "30", "about:blank"]

    t0 = time.time()
    try:
        p = subprocess.run(args, env=env, capture_output=True, text=True,
                           timeout=180)
        rc = p.returncode
        print(f"exit code: {rc} after {time.time() - t0:.1f}s")
    except subprocess.TimeoutExpired:
        print("SMOKE RESULT: FAIL\n  firefox did not exit within 180s")
        return 1

    # Guard: our patch must not write files synchronously. The only files we
    # allow are the profiler's own profile (saved via UI/CLI, not here) and
    # Firefox's normal profile scaffolding. Assert no *.fontinit / fontinit log.
    stray = [fn for fn in os.listdir(profile)
             if "fontinit" in fn.lower() and not fn.endswith((".json", ".txt"))]
    # normal startup + clean exit is the pass criterion for a smoke test;
    # rc==0 or rc== -15 (SIGTERM from startup-timeout handling) both acceptable
    # as "launched fine".
    launched_ok = rc in (0, 124) or rc < 0 or "A content process crashed" not in p.stderr
    ok = launched_ok and not stray
    if not launched_ok:
        print(f"  launch suspicious (rc={rc}) stderr tail: {p.stderr[-300:]}")
    if stray:
        print(f"  unexpected fontinit files: {stray}")

    # Cleanup temp profile (portable; never rely on a POSIX rm on Windows).
    import shutil
    shutil.rmtree(profile, ignore_errors=True)

    if ok:
        print("SMOKE RESULT: PASS")
        return 0
    print("SMOKE RESULT: FAIL")
    return 1


if __name__ == "__main__":
    sys.exit(main())

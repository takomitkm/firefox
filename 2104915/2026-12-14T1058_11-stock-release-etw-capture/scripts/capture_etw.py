#!/usr/bin/env python3
"""Stock Firefox 162 ETW capture orchestrator (v3).

Elevated control runs via `gsudo <bat>` with all bats/wprp/results in
C:\\Windows\\Temp (accessible to both the Medium-IL caller and the elevated
tkmta account). Firefox is launched as the CURRENT user (Medium IL). Elevated
results are read back via icacls-granted copies.

Negative control drops ipcmessages. Bounded trace window (screenshot -> tail ->
stop). Never touches the user's pre-existing Firefox (only kills our own tree).
"""
import argparse
import functools
import hashlib
import http.server
import os
import subprocess
import threading
import time
from pathlib import Path

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
SH = Path("C:/Windows/Temp/ffipc")
GSUDO = r"C:\Program Files\gsudo\Current\gsudo.exe"
FF = r"C:\Program Files\Mozilla Firefox\firefox.exe"
WPRP_LOCAL = WS / "scripts" / "FFIPC.wprp"
FIXTURE = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/"
                "instrumentation/gha-repro-extract/fixtures/live-contributors-2026-12-13.html")


def run(cmd, **kw):
    return subprocess.run(cmd, **kw)


def gsudo_bat(name, lines, tag):
    bat = SH / name
    log = SH / f"{tag}-{name}.out"
    inner = "@echo off\r\n" + "\r\n".join(lines) + f"\r\nicacls \"{log}\" /grant Everyone:R >nul 2>&1\r\n"
    bat.write_text(inner, encoding="utf-8")
    if log.exists():
        try:
            log.unlink()
        except OSError:
            pass
    r = run([GSUDO, str(bat)], capture_output=True, text=True, timeout=300)
    out = ""
    try:
        out = log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        out = (r.stdout or "") + "\n" + (r.stderr or "")
    return r, out


def ff_pids():
    r = run(["tasklist", "/FI", "IMAGENAME eq firefox.exe", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=30)
    pids = set()
    for line in (r.stdout or "").splitlines():
        parts = line.strip().split(",")
        if len(parts) >= 2:
            try:
                pids.add(int(parts[1].strip('"')))
            except ValueError:
                pass
    return pids


def serve(port):
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(FIXTURE.parent))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--no-ipcmessages", action="store_true")
    ap.add_argument("--firefox-timeout", type=int, default=30)
    ap.add_argument("--tail", type=float, default=3.0)
    ap.add_argument("--skip-elevated", action="store_true", help="Firefox only (no trace), for profiling dump")
    args = ap.parse_args()
    tag = args.tag
    port = 9300 + (abs(hash(tag)) % 400)
    os.makedirs(WS / "etl", exist_ok=True)
    SH.mkdir(exist_ok=True)
    wprp = SH / "FFIPC.wprp"
    if not wprp.exists():
        import shutil
        shutil.copy2(WPRP_LOCAL, wprp)

    dump = WS / "etl" / f"profile-{tag}.json"
    prof = WS / "etl" / f"profile-{tag}"
    shot = WS / "etl" / f"shot-{tag}.png"
    if shot.exists():
        shot.unlink()

    env = dict(os.environ)
    feats = "stackwalk,processcpu,seqstyle" if args.no_ipcmessages else "ipcmessages,stackwalk,processcpu,seqstyle"
    env.update(MOZ_PROFILER_STARTUP="1", MOZ_PROFILER_STARTUP_ENTRIES="30000000",
               MOZ_PROFILER_STARTUP_INTERVAL="1", MOZ_PROFILER_STARTUP_FEATURES=feats,
               MOZ_PROFILER_SHUTDOWN=str(dump))
    os.makedirs(prof, exist_ok=True)
    url = f"http://127.0.0.1:{port}/{FIXTURE.name}"
    cmd = [FF, "--headless", "--new-instance", "--no-remote", "--profile", prof,
           "--screenshot", str(shot), "--window-size=1280,942", url]

    etl_ws = WS / "etl" / f"ffipc-{tag}.etl"
    etl_sh = SH / f"ffipc-{tag}.etl"

    before = ff_pids()
    srv = serve(port)

    recording = False
    if not args.skip_elevated:
        rs, out = gsudo_bat("start.bat", [
            "wpr -cancel >nul 2>&1",
            f'wpr -start "{wprp}!FFIPC" -filemode',
            "echo START_RC=%errorlevel%",
            "wpr -status",
        ], tag)
        (WS / "etl" / f"wpr-start-{tag}.txt").write_text(
            f"rc={rs.returncode}\nOUT:\n{out}", encoding="utf-8")
        print("=== wpr start ===", out[-500:], flush=True)
        st = run([GSUDO, str(SH / "status.bat")], capture_output=True, text=True, timeout=60) if False else None
        # record-state check
        recording = "START_RC=0" in out and "is currently in the process of recording" in out.lower() or "START_RC=0" in out and "not recording" not in out.lower()
        print("recording flag:", recording, flush=True)

    t0 = time.time()
    p = subprocess.Popen(cmd, env=env)
    mypid = p.pid
    time.sleep(2.0)
    newp = sorted(ff_pids() - before)
    (WS / "etl" / f"pids-{tag}.txt").write_text(
        f"parent_spawn_pid={mypid}\nnew_firefox_pids={newp}\n", encoding="utf-8")
    print("new firefox pids:", newp, flush=True)
    # Wait for screenshot (first paint / initial font init), then a small tail,
    # then let Firefox exit NATURALLY so MOZ_PROFILER_SHUTDOWN writes a complete
    # profile and all ETW markers flush. Only force-kill if it hangs past the
    # overall budget (fallback).
    shot_at = None
    while time.time() - t0 < args.firefox_timeout:
        if shot_at is None and shot.exists():
            shot_at = time.time()
        if shot_at is not None and (time.time() - shot_at) >= args.tail:
            break
        if p.poll() is not None:
            break
        time.sleep(0.25)
    try:
        rc = p.wait(timeout=40)
    except subprocess.TimeoutExpired:
        run(["taskkill", "/T", "/F", "/PID", str(mypid)], capture_output=True, text=True, timeout=30)
        rc = p.wait(timeout=20)
    dur = round(time.time() - t0, 2)
    print(f"firefox rc={rc} wall={dur}s shot_at={shot_at is not None}", flush=True)
    srv.shutdown()

    if not args.skip_elevated:
        rs, out = gsudo_bat("stop.bat", [
            f'wpr -stop "{etl_sh}" "FFIPC {tag}" -compress -force',
            "echo STOP_RC=%errorlevel%",
            'wpr -cancel >nul 2>&1',
            f'certutil -hashfile "{etl_sh}" SHA256',
            f'icacls "{etl_sh}" /grant Everyone:R',
            f'tracerpt "{etl_sh}" -o "{SH}\\dump-{tag}\\" -of CSV -ow',
            f'icacls "{SH}\\dump-{tag}" /grant Everyone:R /T',
        ], tag)
        (WS / "etl" / f"wpr-stop-{tag}.txt").write_text(
            f"rc={rs.returncode}\nOUT:\n{out}", encoding="utf-8")
        print("=== wpr stop ===", out[-500:], flush=True)
        # copy readable ETL back to workspace
        try:
            import shutil
            if etl_sh.exists():
                shutil.copy2(etl_sh, etl_ws)
        except OSError as e:
            print("copy back failed:", e, flush=True)

    if etl_ws.exists():
        b = etl_ws.read_bytes()
        info = (f"etl_bytes={len(b)}\netl_sha256={hashlib.sha256(b).hexdigest()}\n"
                f"firefox_rc={rc}\nduration={dur}\nfeats={feats}\nrecording_flag={recording}\n"
                f"new_pids={newp}\n")
        (WS / "etl" / f"etl-info-{tag}.txt").write_text(info, encoding="utf-8")
        print(info, flush=True)
    else:
        print("ETL NOT PRESENT IN WORKSPACE", flush=True)
        (WS / "etl" / f"etl-info-{tag}.txt").write_text(
            f"etl=MISSING firefox_rc={rc} duration={dur} feats={feats} recording_flag={recording} new_pids={newp}\n",
            encoding="utf-8")


if __name__ == "__main__":
    main()
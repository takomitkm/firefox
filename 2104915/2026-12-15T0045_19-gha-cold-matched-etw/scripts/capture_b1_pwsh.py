#!/usr/bin/env python3
"""Matched GHA-cold capture (warm local cache, per user choice) with reliable
elevated WPR control via pwsh -> gsudo (the path that passed preflight). Firefox
always launched as current Medium-IL user. No page probes, no BiDi.

Usage: python capture_b1_pwsh.py --tag b1-warm-pwsh-1
"""
import argparse
import functools
import hashlib
import http.server
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
SH = Path("C:/Windows/Temp/ffipcb1")
FF = r"C:\Program Files\Mozilla Firefox\firefox.exe"
WPRP = WS / "scripts" / "FFIPC-B1.wprp"
FIXTURE = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/"
               "instrumentation/gha-repro-extract/fixtures/live-contributors-2026-12-13.html")
GSUDO = r"C:\Program Files\gsudo\Current\gsudo.exe"


def pwsh_gsudo(bat: Path, timeout=300):
    """Invoke an elevated bat through pwsh (avoids Git-Bash backslash mangling)."""
    cmd = ["pwsh", "-NoProfile", "-Command",
           f"& '{GSUDO}' '{bat}' 2>&1 | Out-String"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return r


def make_bat(name: str, lines: list[str]) -> Path:
    SH.mkdir(parents=True, exist_ok=True)
    bat = SH / name
    bat.write_text("@echo off\r\n" + "\r\n".join(lines) + "\r\n", encoding="utf-8")
    return bat


def ff_pids():
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq firefox.exe", "/FO", "CSV", "/NH"],
                       capture_output=True, text=True, timeout=30)
    out = set()
    for line in r.stdout.splitlines():
        parts = [p.strip('"') for p in line.split(",")]
        if len(parts) >= 2:
            try:
                out.add(int(parts[1]))
            except ValueError:
                pass
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--firefox-timeout", type=int, default=30)
    ap.add_argument("--tail", type=float, default=3.0)
    args = ap.parse_args()
    tag = args.tag
    port = 9400 + (abs(hash(tag)) % 300)
    dump = WS / "etl" / f"profile-{tag}.json"
    prof = WS / "etl" / f"profile-{tag}"
    shot = WS / "etl" / f"shot-{tag}.png"
    etl_ws = WS / "etl" / f"ffipc-{tag}.etl"
    etl_sh = SH / f"ffipc-{tag}.etl"
    SH.mkdir(parents=True, exist_ok=True)
    shutil.copy2(WPRP, SH / "FFIPC-B1.wprp")
    if shot.exists():
        shot.unlink()
    if prof.exists():
        shutil.rmtree(prof, ignore_errors=True)
    prof.mkdir(parents=True)

    env = dict(os.environ)
    env.update(MOZ_PROFILER_STARTUP="1", MOZ_PROFILER_STARTUP_ENTRIES="30000000",
               MOZ_PROFILER_STARTUP_INTERVAL="1",
               MOZ_PROFILER_STARTUP_FEATURES="cpu,js,leaf,stackwalk,responsiveness,ipcmessages,processcpu,seqstyle",
               MOZ_PROFILER_SHUTDOWN=str(dump))

    before = ff_pids()
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(FIXTURE.parent))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    start_bat = make_bat("start.bat", [
        "wpr -cancel >nul 2>&1",
        f'wpr -start "{SH / "FFIPC-B1.wprp"}!FFIPC" -filemode',
        "echo START_RC=%errorlevel%",
        "wpr -status",
    ])
    st = pwsh_gsudo(start_bat)
    start_txt = st.stdout[-800:]
    (WS / "etl" / f"wpr-start-{tag}.txt").write_text(start_txt, encoding="utf-8")
    print("=== wpr start ===", start_txt[-250:], flush=True)
    if "START_RC=0" not in start_txt:
        srv.shutdown()
        raise SystemExit("WPR START FAILED; no Firefox capture attempted")

    t0 = time.time()
    cmd = [FF, "--headless", "--new-instance", "--no-remote", "--profile", str(prof),
           "--screenshot", str(shot), "--window-size=1280,942",
           f"http://127.0.0.1:{port}/{FIXTURE.name}"]
    p = subprocess.Popen(cmd, env=env)
    mypid = p.pid
    time.sleep(2)
    newp = sorted(ff_pids() - before)
    (WS / "etl" / f"pids-{tag}.txt").write_text(
        f"parent_spawn_pid={mypid}\nnew_firefox_pids={newp}\n", encoding="utf-8")
    print("new firefox pids:", newp, flush=True)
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
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(mypid)], capture_output=True, timeout=30)
        rc = p.wait(timeout=20)
    dur = round(time.time() - t0, 2)
    srv.shutdown()
    print(f"firefox rc={rc} wall={dur}s shot={shot_at is not None}", flush=True)

    stop_bat = make_bat("stop.bat", [
        f'wpr -stop "{etl_sh}" "B1 {tag}" -compress -force',
        "echo STOP_RC=%errorlevel%",
        f'certutil -hashfile "{etl_sh}" SHA256',
        f'icacls "{etl_sh}" /grant Everyone:R',
    ])
    sp = pwsh_gsudo(stop_bat)
    stop_txt = sp.stdout[-1000:]
    (WS / "etl" / f"wpr-stop-{tag}.txt").write_text(stop_txt, encoding="utf-8")
    print("=== wpr stop ===", stop_txt[-250:], flush=True)
    if etl_sh.exists():
        shutil.copy2(etl_sh, etl_ws)
    else:
        print("ETL NOT PRESENT IN WORKSPACE", flush=True)
    if etl_ws.exists():
        info = (f"etl_bytes={etl_ws.stat().st_size}\n"
                f"etl_sha256={hashlib.sha256(etl_ws.read_bytes()).hexdigest()}\n"
                f"firefox_rc={rc}\nduration={dur}\nnew_pids={newp}\n")
        (WS / "etl" / f"etl-info-{tag}.txt").write_text(info, encoding="utf-8")
        print(info, flush=True)


if __name__ == "__main__":
    main()

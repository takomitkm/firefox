#!/usr/bin/env python3
"""Stage session 11 (stock-release ETW capture + patch audit) into the artifacts repo.

Usage:
    python stage_session11.py            # build the session folder, no git
    python stage_session11.py --clean    # drop a previously staged folder first (to recycle)

Layout produced under <repo>/2104915/2026-12-14T1058_11-stock-release-etw-capture/:
    README.md
    reports/            the session report
    scripts/            ETW capture + parse/correlate scripts (text)
    evidence/           exact-REV source evidence + provider blocker text
    capture-logs/       wpr/etl/pid text logs
    analysis/           regenerated analysis stdout + compact extracts + raw manifest
    patch-audit/        v1/v2 patches, mod tree, divergence diff, audit outputs
"""
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

os.environ.setdefault("PYTHONUTF8", "1")

ETW = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
DIAG = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic")
REPO = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-repo")
SESS_NAME = "2026-12-14T1058_11-stock-release-etw-capture"
SESS = REPO / "2104915" / SESS_NAME
PARSED = ETW / "etl" / "dp5-parsed"
PY = sys.executable
PARENT_PID = "25436"
PARENT_TID = "30480"
CONTENT_PID = "11248"
CONTENT_TID = "28740"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


SCRIPTS = ETW / "scripts"


def run(cwd: Path, args: list[str]) -> str:
    """Run a script and return stdout+stderr as text (never raises the batch)."""
    r = subprocess.run([PY, str(SCRIPTS / args[0]), *args[1:]], cwd=str(cwd),
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=1800)
    return f"$ {args[0]} (cwd={cwd.name})\n[exit {r.returncode}]\n--- stdout ---\n{r.stdout}\n--- stderr ---\n{r.stderr}\n"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def copy(src: Path, dst: Path) -> bool:
    if not src.is_file():
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return True


def pt(x: str) -> datetime:
    return datetime.fromisoformat(x)


def isfont(p: str) -> bool:
    pl = (p or "").lower().replace("\\", "/")
    return ("/fonts/" in pl or pl.endswith((".ttf", ".ttc", ".otf", ".woff", ".woff2"))
            or "fontcache" in pl or "dwrite" in pl)


def main() -> None:
    if "--clean" in sys.argv and SESS.exists():
        print(f"REFUSE-INLINE-DELETE: move {SESS} to recycle via scripts/recycle.ps1")
        return
    SESS.mkdir(parents=True, exist_ok=True)

    # ---- 1. report + scripts -------------------------------------------------
    copy(ETW / "reports" / "LOADCMAPS-STOCK-RELEASE-ETW-CAPTURE-REPORT.md",
         SESS / "reports" / "LOADCMAPS-STOCK-RELEASE-ETW-CAPTURE-REPORT.md")
    scripts = []
    for p in sorted((ETW / "scripts").iterdir()):
        if p.is_file() and p.suffix.lower() in (".py", ".ps1", ".bat", ".wprp", ".txt"):
            if copy(p, SESS / "scripts" / p.name):
                scripts.append(p.name)

    # ---- 2. curated evidence -------------------------------------------------
    keep_evidence = ["REV_bmst.h", "REV_mozglue_baseprofiler_public_BaseMarkerSchema.h",
                     "REV_mozglue_baseprofiler_public_ProfilerMarkerTypes.h",
                     "REV_tools_profiler_core_ETWTools.cpp", "REV_tools_profiler_core_platform.cpp",
                     "REV_tools_profiler_public_ETWTools.h", "REV_tools_profiler_public_ProfilerMarkers.h",
                     "bps.h", "bps2.h", "ps.h", "p2.h", "etw-blocker-evidence.txt"]
    for name in keep_evidence:
        copy(ETW / "evidence" / name, SESS / "evidence" / name)
    fails = []
    for name in ("p.tmp", "probe.tmp", "plat.cpp", "rf.h", "pf.inc", "pfeat.h", "pfl.h", "p1.h"):
        f = ETW / "evidence" / name
        if f.is_file():
            fails.append(f"{name:12s} {f.read_text(encoding='utf-8', errors='replace').strip()}")
    dupes = []
    for name in ("gh.tmp",):
        f = ETW / "evidence" / name
        if f.is_file():
            same = f.read_bytes() == (ETW / "evidence" / "bps.h").read_bytes()
            dupes.append(f"{name}: byte-identical to bps.h = {same} (kept only bps.h)")
    write(SESS / "evidence" / "fetch-failures.txt",
          "# Files that do NOT exist at pinned revision 37cde210054934bf909a7b6bb83a4c3e51441d0f\n"
          "# (negative evidence: these header paths were searched for and are absent in Firefox 162)\n\n"
          + "\n".join(fails) + "\n\n# Superseded duplicate fetch caches (not uploaded)\n" + "\n".join(dupes) + "\n")

    # ---- 3. capture logs -----------------------------------------------------
    for p in sorted((ETW / "etl").glob("*.txt")):
        copy(p, SESS / "capture-logs" / p.name)

    # ---- 4. regenerated analysis outputs ------------------------------------
    an = {}
    an["pilot5-correlate.txt"] = run(PARSED, ["correlate.py"])
    an["pilot5-window-analysis.txt"] = run(PARSED, ["window_analysis.py"])
    an["pilot5-correlate-kernel.txt"] = run(PARSED, ["correlate2.py"])
    an["pilot5-fontio.txt"] = run(PARSED, ["fontio.py"])
    an["patch-audit-pairing.txt"] = run(ETW / "scripts", ["pairing_audit.py"])
    an["patch-audit-brace.txt"] = run(DIAG / "scripts", ["brace_check.py"])
    verify_script = DIAG / "scripts" / "verify_patch.py"
    if verify_script.is_file():
        r = subprocess.run([PY, str(verify_script)], cwd=str(DIAG), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=1800)
        an["patch-audit-verify.txt"] = (f"$ verify_patch.py (cwd={DIAG.name})\n[exit {r.returncode}]\n"
                                        f"--- stdout ---\n{r.stdout}\n--- stderr ---\n{r.stderr}\n")
    else:
        an["patch-audit-verify.txt"] = "verify_patch.py not present at staging time\n"
    for k, v in an.items():
        write(SESS / "analysis" / k, v)

    # ---- 5. compact machine-readable extracts --------------------------------
    ff = list(csv.DictReader((PARSED / "firefox_events.csv").open(encoding="utf-8-sig")))
    copy(PARSED / "firefox_events.csv", SESS / "analysis" / "firefox_events.csv")
    ipf = [r for r in ff if r.get("MarkerName") == "PContent::Msg_InitializeFamily"]
    starts = sorted((r for r in ipf if r["Phase"] == "2"), key=lambda r: r["SystemTime"])
    ends = sorted((r for r in ipf if r["Phase"] == "3"), key=lambda r: r["SystemTime"])
    wins = []
    for i, (a, b) in enumerate(zip(starts, ends), 1):
        s, e = pt(a["SystemTime"]), pt(b["SystemTime"])
        wins.append({"tx": i, "pid": a["ProcessId"], "tid": a["ThreadId"],
                     "start": a["SystemTime"], "end": b["SystemTime"],
                     "duration_ms": round((e - s).total_seconds() * 1000, 3),
                     "payload_ticks_start": a.get("StartTime"), "payload_ticks_end": b.get("EndTime"),
                     "payload_ms": round((int(b["EndTime"]) - int(a["StartTime"])) / 10000.0, 3)
                     if a.get("StartTime") and b.get("EndTime") else None})
    kr = list(csv.DictReader((PARSED / "kernel_events.csv").open(encoding="utf-8-sig")))
    keep_rows = [r for r in kr if isfont(r.get("OpenPath"))
                 or (r.get("ProcessId") in (PARENT_PID, CONTENT_PID)
                     and r.get("Name") in ("HardFault", "ReadyThread", "CSwitch"))]
    cols = ["SystemTime", "ProcessId", "ThreadId", "Name"] + sorted({k for r in keep_rows for k in r if k not in ("SystemTime", "ProcessId", "ThreadId", "Name")})
    with (SESS / "analysis" / "kernel_font_and_mainthread_events.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in keep_rows:
            w.writerow({k: r.get(k, "") for k in cols})

    t0 = min(pt(w["start"]) for w in wins)
    t1 = max(pt(w["end"]) for w in wins)
    per_tx = []
    for w_ in wins:
        s, e = pt(w_["start"]), pt(w_["end"])
        inw = [r for r in keep_rows if s <= pt(r["SystemTime"]) <= e]
        fonts = sorted({r["OpenPath"] for r in inw if isfont(r["OpenPath"])})
        per_tx.append({"tx": w_["tx"], "duration_ms": w_["duration_ms"],
                       "font_opens": len([r for r in inw if isfont(r["OpenPath"])]),
                       "font_paths": fonts,
                       "hardfaults_parent": len([r for r in inw if r["Name"] == "HardFault" and r["ThreadId"] == PARENT_TID]),
                       "hardfaults_content": len([r for r in inw if r["Name"] == "HardFault" and r["ThreadId"] == CONTENT_TID]),
                       "readythread_parent": len([r for r in inw if r["Name"] == "ReadyThread" and r["ThreadId"] == PARENT_TID]),
                       "readythread_content": len([r for r in inw if r["Name"] == "ReadyThread" and r["ThreadId"] == CONTENT_TID])})
    summary = {
        "capture": "pilot5", "etl": "etl/ffipc-pilot5.etl",
        "parent": {"pid": PARENT_PID, "geckomain_tid": PARENT_TID},
        "content": {"pid": CONTENT_PID, "geckomain_tid": CONTENT_TID},
        "firefox_provider_event_rows": len(ff),
        "initializefamily_marker_events": len(ipf),
        "transactions": wins,
        "per_transaction_kernel_evidence": per_tx,
        "block_window": {"start": t0.isoformat(), "end": t1.isoformat(),
                         "span_ms": round((t1 - t0).total_seconds() * 1000, 3)},
        "kernel_rows_kept": len(keep_rows),
        "note": "ETW payload StartTime/EndTime are 100 ns ticks; /10000 = ms. Times are the "
                "content-process ETW SystemTime column; parent absolute times are not directly "
                "comparable without the cross-process offset.",
    }
    write(SESS / "analysis" / "ipc-timeline-pilot5.json",
          json.dumps(summary, indent=2, ensure_ascii=False) + "\n")

    # ---- 6. raw binary manifest (binaries stay local) ------------------------
    man = {"generated": "2026-12-14T10:58:00+08:00",
           "reason": "Binary/raw evidence is intentionally NOT pushed to the artifacts branch "
                     "(text outputs only, per project convention; several files exceed GitHub limits).",
           "files": []}
    for rel in ("etl/ffipc-pilot5.etl", "etl/ffipc-negctl.etl", "etl/ffipc-pilot4.etl",
                "etl/profile-pilot5.json", "etl/profile-negctl.json", "etl/profile-pilot4.json",
                "etl/shot-pilot5.png", "etl/shot-negctl.png", "etl/shot-pilot4.png",
                "etl/shot-pilot3.png", "etl/shot-pilot2.png",
                "etl/dp5/trace.csv", "etl/dp4/trace.csv", "etl/dpneg/trace.csv",
                "etl/dp5-parsed/kernel_events2.csv"):
        p = ETW / rel
        if not p.is_file():
            continue
        st = p.stat()
        big = st.st_size > 200 * 1024 * 1024
        entry = {"path": rel, "bytes": st.st_size,
                 "mtime": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                 "sha256": None if big else sha256(p),
                 "hash_note": "not hashed (multi-GB derived file; reproducible from the ETL with "
                              "scripts/parse_trace.py + parse_kernel.py)" if big else None}
        man["files"].append(entry)
        print("hashed", rel, entry["bytes"], "big" if big else entry["sha256"][:16], flush=True)
    write(SESS / "analysis" / "raw-capture-manifest.json",
          json.dumps(man, indent=2, ensure_ascii=False) + "\n")

    # ---- 7. patch audit bundle ----------------------------------------------
    pb = SESS / "patch-audit"
    copy(DIAG / "patch" / "fontinit-diagnostic.patch", pb / "fontinit-diagnostic.patch")
    copy(DIAG / "patch" / "fontinit-diagnostic.v2.patch", pb / "fontinit-diagnostic.v2.patch")
    copy(DIAG / "patch" / "FontInitDiagnostics.v2.h", pb / "FontInitDiagnostics.v2.h")
    copy(DIAG / "patch-tree" / "mod-vs-v2.diff", pb / "mod-vs-v2.diff")
    for p in sorted((DIAG / "patch-tree" / "mod").rglob("*")):
        if p.is_file():
            rel = p.relative_to(DIAG / "patch-tree" / "mod").as_posix()
            copy(p, pb / "mod-tree" / rel)
    for name in ("regen_v2_patch.py", "regenerate_patch.py", "verify_patch.py", "brace_check.py",
                 "marker_lint.py", "inline_newfile.py"):
        copy(DIAG / "scripts" / name, pb / "scripts" / name)
    ph = {}
    for p in sorted(pb.rglob("*")):
        if p.is_file():
            ph[p.relative_to(pb).as_posix()] = {"bytes": p.stat().st_size, "sha256": sha256(p)}
    write(pb / "MANIFEST.json", json.dumps(ph, indent=2) + "\n")

    # ---- 8. counts for README / INDEX ---------------------------------------
    files = [p for p in SESS.rglob("*") if p.is_file()]
    total = sum(p.stat().st_size for p in files)
    groups = Counter(p.relative_to(SESS).parts[0] if p.relative_to(SESS).parts[0] != SESS_NAME else "." for p in files)
    print(f"\nstaged files={len(files)} bytes={total} ({total/1024:.1f} KB)")
    print("by top dir:", dict(groups))
    write(SESS / "FILELIST.txt",
          "\n".join(f"{p.relative_to(SESS).as_posix():70s} {p.stat().st_size:10d}" for p in sorted(files)) + "\n")


if __name__ == "__main__":
    main()

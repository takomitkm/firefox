#!/usr/bin/env python3
"""Write experiment matrix plan with per-condition STATUS and blockers."""
from pathlib import Path
import csv, json

P = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-repo/2104915/phase-22")
rows = [
    # id, path, os_cache, profile, bidi, target_runs, status, blocker
    ("A1", "glyph fallback (SearchAllFontsForChar->InitializeFamily(...,true))", "cold candidate", "fresh", "off", 3, "PENDING AUTHORIZATION", "needs isolated Windows runner/VM snapshot; GHA font-cold.yml exists but dispatch+matrix extension not authorized this round"),
    ("A2", "same as A1", "cold candidate", "fresh", "connected idle", 3, "PENDING AUTHORIZATION", "same as A1 + Remote Agent idle harness must be added to capture script"),
    ("A3", "same as A1", "cold candidate", "fresh", "~400ms polling (original)", 3, "PENDING AUTHORIZATION", "same as A1; original expression/script must be recovered or marked reconstructed"),
    ("A4", "same as A1", "warm", "fresh", "off", 3, "PENDING AUTHORIZATION", "local warm host available but no new Firefox run authorized without full matrix; GHA run needed for matched harness"),
    ("A5", "same as A1", "warm", "fresh", "~400ms polling", 3, "PENDING AUTHORIZATION", "same as A4"),
    ("B1", "explicit CSS family (AddFamilyToFontList->InitializeFamily)", "cold candidate", "fresh", "off", 3, "PENDING AUTHORIZATION", "needs distinct fixture whose profiler stack proves AddFamilyToFontList; GHA dispatch not authorized"),
    ("B1", "explicit CSS family", "warm", "fresh", "off", 3, "PENDING AUTHORIZATION", "fixture + local warm run not authorized"),
    ("B2", "preference font (WhichPrefFontSupportsChar->InitializeFamily)", "cold candidate", "fresh", "off", 3, "NOT VERIFIED FIXTURE", "no validated fixture found that deterministically enters WhichPrefFontSupportsChar; must be built/verified before runs"),
    ("B2", "preference font", "warm", "fresh", "off", 3, "NOT VERIFIED FIXTURE", "same as above"),
    ("B3", "glyph fallback (same as A1)", "cold candidate", "fresh", "off", 3, "PENDING AUTHORIZATION", "shares A1 fixture/harness; GHA dispatch not authorized"),
    ("B3", "glyph fallback", "warm", "fresh", "off", 3, "PENDING AUTHORIZATION", "shares A4"),
]
with (P / "capture-matrix.csv").open("w", encoding="utf-8", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["condition_id", "call_path", "os_cache", "profile", "bidi", "target_valid_runs",
                "status", "blocker"])
    w.writerows(rows)

env = {
    "frozen_fixture": {
        "path": "S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/instrumentation/gha-repro-extract/fixtures/live-contributors-2026-12-13.html",
        "sha256": "c34aadb56d7c56e5bf1b59f63ec1112830b49dbfa167e5defa1e63083d7be20d",
        "bytes": 3652513,
        "note": "2026-12-13 frozen snapshot; do NOT substitute live contributors page",
    },
    "gha_workflow_available": {
        "repo": "takomitkm/magpie", "path": ".github/workflows/font-cold.yml",
        "state": "active", "historical_run": 49125630223,
        "note": "dispatch and matrix extension require explicit user authorization",
    },
    "local_environment": {
        "firefox": "C:/Program Files/Mozilla Firefox/firefox.exe (162.0)",
        "wpr": "C:/Windows/System32/wpr.exe",
        "os_build": "10.0.26300.10251",
        "vm_snapshot": "NOT AVAILABLE",
        "os_font_cache_cold": "NOT VERIFIED (host warm; no cache manipulation allowed)",
        "diagnostic_build": "BLOCKED (no MSVC/mach/source tree on this host)",
        "disk_free_gb": 23,
    },
    "cold_definitions": {
        "firefox_process_cold": "new process after no residual firefox.exe",
        "firefox_profile_cold": "new --profile directory per run",
        "os_level_font_cache": "unverified unless isolated VM snapshot/revert or fresh hosted runner with FontCache state recorded",
    },
}
(P / "capture-environment.json").write_text(json.dumps(env, indent=2, ensure_ascii=False), encoding="utf-8")
print("wrote capture-matrix.csv + capture-environment.json")

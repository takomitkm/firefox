#!/usr/bin/env python3
"""Assemble a staging tree: 2104915/<session-timestamp>/... with text-class outputs only.

Result: writes S:/apps/llm/agentwork/.tmp/fontipc-2104915-stage/ plus prints per-folder
file counts and total size. Does NOT touch git or the remote.
"""
import shutil
from pathlib import Path

STAGE = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-stage")
ART = STAGE / "2104915"

# (session-folder, description, [source roots to harvest, each with a label subdir])
SESSIONS = [
    ("2026-12-12T1941_00-bug2104915-layout-rootcause-and-filing",
     "Original Bug 2104915 filing: contributors-wall freeze root cause + Bugzilla draft",
     [("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic",
       ["report.md", "root-cause-report.md", "environment.json", "marker-summary.json",
        "stage-analysis.json", "timings-runr1.json", "timings-runr2.json", "timings-runv0.json",
        "timings-clean-clean1.json", "timings-clean-clean4.json", "timings-runautolocal.json",
        "bugzilla-drafts"], True)]),
    ("2026-12-13T1033_01-cv-wall-layout-rootcause",
     "content-visibility wall layout root cause (bench/probe session)",
     [("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915",
       ["ROOT-CAUSE-REPORT.md", "analyze_initial_layout.py", "sample_stacks.py",
        "analyze_profile.py", "live_capture.py", "live_bench.py", "variant_bench.py",
        "bench_driver.py", "bench_driver_nojs.py", "viewport_probe.py", "vp_probe.py",
        "skip_probe.py", "longtask_probe.py", "cvstate_probe.py", "frame_gap_probe.py",
        "micro_run.py", "cis_probe.py", "cis2.py", "split_probe.py", "shot_run.py",
        "bench-results", "bench_auto.html", "bench_visible.html", "bench_100rows.html"], False)]),
    ("2026-12-13T2150_02-symbolication-bench-matrix",
     "Profile symbolication + font-IPC benchmark matrix",
     [("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915",
       ["CORRECTED-FINDINGS.md", "FINAL-DELIVERABLE.md", "symbolize.py",
        "symbolicate_profile.py", "bench_matrix.py", "analyze_matrix.py", "analyze_matrix2.py",
        "symbols", "bench-results/matrix-213541.json"], False)]),
    ("2026-12-14T0038_03-font-ipc-decision-and-crossbug",
     "Font-IPC phase decision + cross-bug reconciliation (GHA path B setup)",
     [("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915",
       ["FONT-IPC-PHASE1-6-DECISION.md", "CROSS-BUG-RECONCILIATION.md", "PHASE2-FONT-IPC-SOURCE.md",
        "PHASE3-OPTIONS.md", "trace_init_chains.py", "analyze_gha_profiles.py",
        "fetch_bugs.py", "fetch_comments.py", "bugzilla", "gha-results/49125630223/live-init-chains.json",
        "gha-results/49125630223/live-symbolized.json", "gha-results/49125630223/repro-symbolized.json",
        "gha-results/49125630223/font-cold-live/metrics-summary.json",
        "gha-results/49125630223/font-cold-live/run-cold_live_1.json",
        "gha-results/49125630223/font-cold-live/run-cold_live_2.json",
        "gha-results/49125630223/font-cold-live/run-cold_live_3.json",
        "gha-results/49125630223/font-cold-repro/metrics-summary.json",
        "gha-results/49125630223/font-cold-repro/run-cold_repro_1.json",
        "gha-results/49125630223/font-cold-repro/run-cold_repro_2.json",
        "gha-results/49125630223/font-cold-repro/run-cold_repro_3.json",
        "gha-results/49125630223/repro.zip"], False)]),
    ("2026-12-14T0130_04-investigation-a-final-verdict",
     "fontipc-investigation-a: r1 922ms font-IPC verdict + source verification",
     [("S:/apps/llm/agentwork/.tmp/fontipc-investigation-a",
       ["FINAL-VERDICT.md", "scripts", "src-verify", "evidence/hash-manifest.json"], False)]),
    ("2026-12-14T0158_05-parent-side-922ms-attribution",
     "fontipc-parent-investigation: parent-side 922ms attribution",
     [("S:/apps/llm/agentwork/.tmp/fontipc-parent-investigation", ["reports", "scripts", "analysis", "evidence"], False)]),
    ("2026-12-14T0230_06-harness-contamination-ab",
     "fontipc-harness-control: BiDi/no-BiDi A/B contamination experiment",
     [("S:/apps/llm/agentwork/.tmp/fontipc-harness-control", ["reports", "scripts", "analysis"], False)]),
    ("2026-12-14T0415_07-path-b-cold-font-rootcause",
     "fontipc-path-b-investigation: GHA cold-font 294ms root cause",
     [("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation",
       ["reports", "scripts", "analysis", "evidence", "instrumentation"], False)]),
    ("2026-12-14T0521_08-path-b-dispatch-review",
     "fontipc-path-b-dispatch-investigation: parent JS identity + IPC dispatch correction",
     [("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation",
       ["reports", "scripts", "analysis", "evidence"], False)]),
    ("2026-12-14T0612_09-loadcmaps-head-of-line",
     "fontipc-loadcmaps-investigation: LoadCmapsRunnable head-of-line blocking",
     [("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation",
       ["reports", "scripts", "analysis", "evidence"], False)]),
    ("2026-12-14T0735_10-loadcmaps-diagnostic-patch",
     "fontipc-loadcmaps-diagnostic: diagnostic instrumentation patch (this session)",
     [("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic",
       ["reports", "scripts", "analysis", "patch", "patch-tree/mod/gfx/thebes/FontInitDiagnostics.h",
        "patch-tree/mod/gfx/thebes/gfxPlatformFontList.cpp", "patch-tree/mod/gfx/thebes/gfxDWriteFontList.cpp",
        "patch-tree/mod/gfx/thebes/SharedFontList.cpp", "patch-tree/mod/dom/ipc/ContentParent.cpp",
        "patch-tree/mod/ipc/glue/MessageChannel.cpp", "patch-tree/mod/ipc/glue/MessageChannel.h",
        "evidence/input-evidence-manifest.json"], False)]),
]

TEXT_EXT = {".md", ".py", ".json", ".txt", ".yml", ".yaml", ".patch", ".diff",
            ".cpp", ".h", ".wprp", ".csv", ".cfg", ".toml", ".bat", ".ps1"}
SKIP_NAME_SUBSTR = ("profile-", "xul.pdb", "xul.pd_", "__pycache__", ".pyc",
                    "evidence-snapshot", ".etl", ".png", "repro.zip", "wpt_tree.json",
                    ".sqlite", ".lz4")
SKIP_SIZE = 20 * 1024 * 1024


def accept(p: Path) -> bool:
    if any(s in p.name for s in SKIP_NAME_SUBSTR):
        return False
    if p.suffix.lower() not in TEXT_EXT and p.name not in ("REV.txt",):
        return False
    try:
        if p.stat().st_size > SKIP_SIZE:
            return False
    except OSError:
        return False
    return True


def copy_item(src_root: Path, rel: str, dest_root: Path, preserve_rel: bool) -> int:
    src = src_root / rel
    if not src.exists():
        return 0
    n = 0
    if src.is_file():
        if accept(src):
            d = dest_root / rel if preserve_rel else dest_root / src.name
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, d)
            n += 1
        return n
    for f in src.rglob("*"):
        if f.is_file() and accept(f):
            relf = f.relative_to(src_root)
            d = dest_root / relf
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, d)
            n += 1
    return n


def main() -> None:
    if STAGE.exists():
        shutil.rmtree(STAGE)
    ART.mkdir(parents=True)
    index_lines = ["# Bug 2104915 investigation artifacts", "",
                   "Text/class outputs (reports, analysis JSON/logs, scripts, diff/patch),",
                   "one folder per result-producing session, ordered by time.",
                   "Raw evidence profiles (large .json) intentionally excluded.", ""]
    total = 0
    files_total = 0
    for folder, desc, items in [(s[0], s[1], s[2]) for s in SESSIONS]:
        dest = ART / folder
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "README.md").write_text(f"# {folder}\n\n{desc}\n", encoding="utf-8")
        cnt = 0
        for root_str, rel_list, preserve in items:
            root = Path(root_str)
            for rel in rel_list:
                cnt += copy_item(root, rel, dest, preserve)
        sz = sum(f.stat().st_size for f in dest.rglob("*") if f.is_file())
        total += sz
        files_total += cnt
        index_lines.append(f"- `{folder}/` — {desc} ({cnt} files, {sz/1024:.0f} KB)")
        print(f"{folder}: {cnt} files, {sz/1024:.0f} KB")
    (ART / "INDEX.md").write_text("\n".join(index_lines) + "\n", encoding="utf-8")
    print(f"\nTOTAL {files_total} files, {total/1024/1024:.1f} MB under {ART}")


if __name__ == "__main__":
    main()

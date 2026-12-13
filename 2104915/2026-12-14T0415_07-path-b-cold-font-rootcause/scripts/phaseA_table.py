#!/usr/bin/env python3
"""Generate a compact per-transaction table from the Phase A correlation data."""
import json
from pathlib import Path

A = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis")
OUT = A / "phaseA-transaction-table.md"


def main():
    corr = json.loads((A / "phaseA-parent-correlation.json").read_text(encoding="utf-8"))
    detail = json.loads((A / "phaseA-detailed-classification.json").read_text(encoding="utf-8"))
    lines = ["# Phase A — Per-transaction parent correlation (GHA cold_live_1)",
             "",
             "Source: `profile-cold_live_1.json` (GHA run 49125630223), 1 ms profiler interval.",
             "IPC intervals decoded from SplitStackMarker phase-2 (start) and phase-3 (end) rows.",
             "",
             "| IPC | Start (ms) | End (ms) | Duration (ms) | Parent GeckoMain samples | GeckoMain CPU (ms) | Parent worker samples | InitializeFamily hits | ReadCMAP hits | Other font hits | CPU delta (ms) |",
             "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for tx in corr["profile-cold_live_1.json"]["transactions"]:
        idx = tx["index"]
        gm = tx["transaction"].get("GeckoMain", {})
        workers = sum(v["samples"] for k, v in tx["transaction"].items() if k != "GeckoMain")
        tags = gm.get("tag_hits", {})
        cpu = gm.get("cpu_delta_ns", 0) / 1e6
        init = tags.get("InitializeFamily", 0)
        rc = tags.get("ReadCMAP", 0)
        other = sum(v for k, v in tags.items() if k not in ("InitializeFamily", "ReadCMAP"))
        lines.append(f"| {idx} | {tx['start']:.4f} | {tx['end']:.4f} | {tx['duration']:.4f} | {gm.get('samples',0)} | {cpu:.3f} | {workers} | {init} | {rc} | {other} | {cpu:.3f} |")
    lines += ["",
              "## Detailed GeckoMain categories inside each transaction",
              "",
              "| IPC | Categories (sample counts) | Font samples inside |",
              "|---:|---|---:|"]
    for k, v in detail.items():
        cats = ", ".join(f"{a}={b}" for a, b in sorted(v["categories"].items(), key=lambda x: -x[1]))
        lines.append(f"| {k[2:]} | {cats} | {len(v['font_samples'])} |")
    lines += ["",
              "## Notes",
              "",
              "- 1 ms sample interval; tx2 (0.373 ms) and tx5 (0.210 ms) are shorter than one sample period and cannot be resolved.",
              "- Zero font-related samples inside any transaction (verified twice with expanded symbol cache).",
              "- All 358 ReadCMAP samples occur at 1531–1898 ms, 723–1090 ms after tx6 ends at 808.101 ms.",
              "- Parent CPU density during tx3 = 173.775 ms / 194 samples = 0.896 ms/sample (near 100% busy), but the work is JS parsing/compilation, not font initialization.",
              ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Verify selected original evidence files still match the inventory manifest."""
import hashlib
import json
from pathlib import Path

M = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/evidence/original-evidence-inventory.json")
NEEDLES = ("profile-cold_live_1.json", "FINAL-VERDICT.md", "phase5-gha-audit.md", "profile-runr1.json")


def main():
    m = json.loads(M.read_text(encoding="utf-8"))
    checked = 0
    for e in m["entries"]:
        if "sha256" not in e or not any(n in e["path"] for n in NEEDLES):
            continue
        p = Path(e["path"])
        if not p.exists():
            print(f"MISSING {e['path']}")
            continue
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        name = p.name
        print(f"{name}: {'MATCH' if h == e['sha256'] else 'MISMATCH'}")
        checked += 1
    print(f"checked {checked} files")


if __name__ == "__main__":
    main()

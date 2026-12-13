#!/usr/bin/env python3
"""Read-only SHA-256 inventory of the prior PATH-B workspace and key GHA evidence.

Writes only into the new dispatch-investigation workspace.
"""
import hashlib
import json
from pathlib import Path

ROOTS = [
    Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation"),
    Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223"),
]
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation/evidence/prior-evidence-inventory.json")


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    entries = []
    seen = set()
    for root in ROOTS:
        if not root.exists():
            continue
        for p in sorted(root.rglob("*")):
            if not p.is_file():
                continue
            key = str(p)
            if key in seen:
                continue
            seen.add(key)
            try:
                st = p.stat()
                entries.append({"path": key, "sha256": sha256(p), "bytes": st.st_size, "mtime": st.st_mtime})
            except OSError as e:
                entries.append({"path": key, "error": str(e)})
    entries.sort(key=lambda x: x["path"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"generated": "2026-12-14", "count": len(entries), "entries": entries}, indent=1), encoding="utf-8")
    print(f"wrote {OUT} with {len(entries)} entries")


if __name__ == "__main__":
    main()

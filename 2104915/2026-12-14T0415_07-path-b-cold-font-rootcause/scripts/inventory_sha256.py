#!/usr/bin/env python3
"""Read-only SHA-256 inventory of PATH-B inputs. Writes manifest to new workspace only."""
import hashlib
import json
import os
from pathlib import Path

ROOTS = [
    Path("S:/apps/llm/agentwork/.tmp/fontipc-investigation-a"),
    Path("S:/apps/llm/agentwork/.tmp/fontipc-parent-investigation"),
    Path("S:/apps/llm/agentwork/.tmp/fontipc-harness-control"),
    Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic"),
]
EXTRA = [
    Path("S:/apps/llm/agentwork/.tmp/fontipc-harness-control/analysis/phase5-gha-audit.md"),
]
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/evidence/original-evidence-inventory.json")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    entries = []
    seen = set()
    for root in ROOTS:
        if not root.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d != "profile-cold_live_1" or root.name != "fontipc-harness-control"]
            for name in filenames:
                p = Path(dirpath) / name
                rel = str(p)
                if rel in seen:
                    continue
                seen.add(rel)
                try:
                    st = p.stat()
                    entries.append({
                        "path": rel,
                        "sha256": sha256(p),
                        "bytes": st.st_size,
                        "mtime_utc": st.st_mtime,
                    })
                except OSError as e:
                    entries.append({"path": rel, "error": str(e)})
    for p in EXTRA:
        rel = str(p)
        if rel not in seen and p.exists():
            seen.add(rel)
            st = p.stat()
            entries.append({"path": rel, "sha256": sha256(p), "bytes": st.st_size, "mtime_utc": st.st_mtime})
    entries.sort(key=lambda x: x["path"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"generated": "2026-12-14", "count": len(entries), "entries": entries}, indent=1), encoding="utf-8")
    print(f"wrote {OUT} with {len(entries)} entries")


if __name__ == "__main__":
    main()

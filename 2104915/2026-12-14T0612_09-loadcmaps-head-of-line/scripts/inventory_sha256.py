#!/usr/bin/env python3
"""Read-only inventory + SHA-256 of prior workspaces and key raw evidence."""
import hashlib
import json
from pathlib import Path

OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/evidence/prior-evidence-manifest.json")
ROOTS = [
    Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation"),
    Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation"),
    Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223"),
]
# These are the authoritative raw profiles and prior hash-manifest entries.
EXTRA = [
    Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/profile-runr1.json"),
    Path("S:/apps/llm/agentwork/.tmp/fontipc-parent-investigation/evidence/hash-manifest.json"),
]


def h(p: Path) -> str:
    x = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            x.update(chunk)
    return x.hexdigest()


def main() -> None:
    entries = []
    seen = set()
    for root in ROOTS + EXTRA:
        if not root.exists():
            continue
        paths = [root] if root in EXTRA else sorted(p for p in root.rglob("*") if p.is_file())
        for p in paths:
            k = str(p)
            if k in seen:
                continue
            seen.add(k)
            try:
                st = p.stat()
                entries.append({"path": k, "sha256": h(p), "bytes": st.st_size, "mtime": st.st_mtime})
            except OSError as e:
                entries.append({"path": k, "error": str(e)})
    entries.sort(key=lambda x: x["path"])
    OUT.write_text(json.dumps({"generated": "2026-12-14", "count": len(entries), "entries": entries}, indent=1), encoding="utf-8")
    print(f"wrote {OUT} with {len(entries)} entries")


if __name__ == "__main__":
    main()

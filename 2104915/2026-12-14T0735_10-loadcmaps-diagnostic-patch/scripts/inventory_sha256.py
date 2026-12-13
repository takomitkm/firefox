#!/usr/bin/env python3
"""Read-only SHA-256 inventory of all input evidence for the diagnostic task."""
import hashlib
import json
from pathlib import Path

OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic/evidence/input-evidence-manifest.json")
ROOTS = [
    Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation"),
    Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation"),
]
EXTRA = [
    Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation/reports/PATH-B-DISPATCH-ROOT-CAUSE-REVIEW.md"),
    Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json"),
]


def h(p: Path) -> str:
    x = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            x.update(chunk)
    return x.hexdigest()


def main() -> None:
    entries, seen = [], set()
    for root in ROOTS:
        if not root.exists():
            continue
        for p in sorted(root.rglob("*")):
            if not p.is_file():
                continue
            k = str(p)
            if k in seen:
                continue
            seen.add(k)
            try:
                st = p.stat()
                entries.append({"path": k, "sha256": h(p), "bytes": st.st_size})
            except OSError as e:
                entries.append({"path": k, "error": str(e)})
    for p in EXTRA:
        if p.exists() and str(p) not in seen:
            seen.add(str(p))
            st = p.stat()
            entries.append({"path": str(p), "sha256": h(p), "bytes": st.st_size})
    entries.sort(key=lambda x: x["path"])
    OUT.write_text(json.dumps({"generated": "2026-12-14", "count": len(entries), "entries": entries}, indent=1), encoding="utf-8")
    print(f"wrote {OUT} with {len(entries)} entries")


if __name__ == "__main__":
    main()

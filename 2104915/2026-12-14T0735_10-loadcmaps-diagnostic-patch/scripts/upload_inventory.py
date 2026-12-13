#!/usr/bin/env python3
"""Read-only inventory: list artifact files with mtime/size, grouped by hour, excluding huge raw profiles."""
import datetime as dt
import json
from pathlib import Path

ROOTS = [
    Path("S:/apps/llm/agentwork/.tmp/fontipc-investigation-a"),
    Path("S:/apps/llm/agentwork/.tmp/fontipc-parent-investigation"),
    Path("S:/apps/llm/agentwork/.tmp/fontipc-harness-control"),
    Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation"),
    Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation"),
    Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation"),
    Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic"),
    Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915"),
]
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-diagnostic/upload-inventory.json")
SKIP_PARTS = {"profile-cold_live_1", "profile-cold_live_2", "profile-cold_live_3",
              "profile-cold_repro_1", "profile-cold_repro_2", "profile-cold_repro_3",
              "profile-B_r1", "profile-B_r2", "profile-B_r3", "profile-A_r1h", "profile-A_r3n"}
BIG = 15 * 1024 * 1024


def main() -> None:
    rows = []
    for root in ROOTS:
        if not root.exists():
            continue
        for p in root.rglob("*"):
            if not p.is_file():
                continue
            parts = set(p.parts)
            if parts & SKIP_PARTS:
                continue
            rel = p.relative_to(root)
            st = p.stat()
            rows.append({"root": root.name, "rel": str(rel).replace("\\", "/"),
                         "bytes": st.st_size, "mtime": st.st_mtime})
    rows.sort(key=lambda r: r["mtime"])
    # print grouped by hour
    cur = None
    for r in rows:
        t = dt.datetime.fromtimestamp(r["mtime"])
        hour = t.strftime("%Y-%m-%d %H")
        if hour != cur:
            print(f"\n--- {hour} ---")
            cur = hour
        if r["bytes"] > BIG:
            print(f"  SKIP-BIG {r['bytes']/1e6:8.1f}MB {r['root']}/{r['rel']}")
        else:
            print(f"  {t.strftime('%H:%M')} {r['bytes']/1024:8.0f}KB {r['root']}/{r['rel']}")
    OUT.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(f"\nwrote {OUT} ({len(rows)} files)")


if __name__ == "__main__":
    main()
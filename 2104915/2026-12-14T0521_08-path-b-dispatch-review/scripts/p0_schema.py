#!/usr/bin/env python3
"""P0 step 1: inspect Gecko processed-profile schema for JS frame identity fields."""
import json
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    print("top keys:", list(d.keys()))
    print("\n--- pages ---")
    pages = d.get("pages")
    print("type:", type(pages).__name__, "len:", len(pages) if hasattr(pages, "__len__") else "?")
    print("first entries:", json.dumps(pages[:3] if isinstance(pages, list) else pages, indent=1)[:1500])
    print("\n--- frameTable ---")
    ft = d["threads"][0]["frameTable"]
    print("schema:", ft["schema"])
    print("rows:", len(ft["data"]))
    print("sample rows:", ft["data"][:5])
    print("\n--- funcTable ---")
    func = d["threads"][0].get("funcTable")
    print("exists:", bool(func))
    if func:
        print("schema:", func["schema"])
        print("rows:", len(func["data"]))
        print("sample rows:", func["data"][:8])
    print("\n--- resourceTable ---")
    rt = d["threads"][0].get("resourceTable")
    print("exists:", bool(rt))
    if rt:
        print("schema:", rt["schema"])
        print("rows:", len(rt["data"]))
        print("sample rows:", rt["data"][:8])
    print("\n--- stackTable ---")
    st = d["threads"][0]["stackTable"]
    print("schema:", st["schema"], "rows:", len(st["data"]), "sample:", st["data"][:3])
    print("\n--- samples ---")
    sam = d["threads"][0]["samples"]
    print("schema:", sam["schema"])
    print("first rows:", sam["data"][:3])
    print("\n--- thread keys ---")
    print(list(d["threads"][0].keys()))
    print("\n--- process 0 keys / pages? ---")
    print(list(d["processes"][0].keys()))
    print("process pages:", json.dumps(d["processes"][0].get("pages"))[:800])
    print("\n--- meta.markerSchema sample ---")
    print(json.dumps(d["meta"].get("markerSchema", [])[:2], indent=1)[:1500])


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Fetch line-level symbols for key font-init caller addresses (read-only; writes analysis JSON)."""
from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/line-symbols-key-addresses.json")
PROXY = urllib.request.ProxyHandler({"http": "http://127.0.0.1:7897", "https": "http://127.0.0.1:7897"})
OPENER = urllib.request.build_opener(PROXY)
URL = "https://symbolication.services.mozilla.com/symbolicate/v5"
BID = "1E17D5D760F3980C4C4C44205044422E1"
BASE = 0x7FF841DC0000  # xul.dll start from profile libs (both parent and content entries)

# key caller frames: TX1/TX2 AddFamilyToFontList, TX3 FindFontForChar<-WhichPrefFontSupportsChar,
# TX4/TX6 SearchAllFontsForChar, plus InitializeFamily sender frame.
ADDRS = [
    0x7FF841F457F5,  # AddFamilyToFontList
    0x7FF8446AEB88,  # FindFontForChar <- WhichPrefFontSupportsChar  (TX3 caller)
    0x7FF8446ACEEB,  # FindFontForChar <- ... CommonFontFallback (TX4/TX6 parent of SearchAll)
    0x7FF8446B0324,  # SearchAllFontsForChar
    0x7FF842365DF8,  # InitializeFamily <- SendInitializeFamily
    0x7FF8446A5973,  # InitScriptRun<unsigned char> (TX1/TX2)
    0x7FF84469B6C5,  # InitScriptRun<char16_t> (TX3-TX6)
]


def symbolize(addrs: list[int]) -> dict:
    body = {"jobs": [{"memoryMap": [["xul.pdb", BID]], "stacks": [[[0, a - BASE] for a in addrs]]}]}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    last_err = None
    for attempt in range(5):
        try:
            payload = json.loads(OPENER.open(req, timeout=120).read())
            frames = payload["results"][0]["stacks"][0]
            out = {}
            for a, f in zip(addrs, frames):
                out[hex(a)] = f
            return out
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(2)
    raise RuntimeError(f"symbolication failed: {last_err}")


def main() -> None:
    frames = symbolize(ADDRS)
    OUT.write_text(json.dumps(frames, indent=1), encoding="utf-8")
    for a, f in frames.items():
        print(a)
        if isinstance(f, dict):
            print("  function:", f.get("function"))
            print("  file:", f.get("file"), "line:", f.get("line"), "col:", f.get("column"))
            for inl in f.get("inlines") or []:
                print("  inline:", inl.get("function"), "@", inl.get("file"), inl.get("line"))
        else:
            print("  raw:", f)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
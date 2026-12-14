#!/usr/bin/env python3
"""Second-pass parity-table and residual wording fixes; preserves original backup."""
from pathlib import Path

P = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw/reports/LOADCMAPS-GHA-COLD-MATCHED-ETW-REPORT.md")
t = P.read_text(encoding="utf-8")
reps = [
    ("| fixture asset 404 (`/r/static/array.js`) | present in original (stringTable contains `array.js`) | same 404 — parity, not divergence |",
     """| fixture asset 404 (`/r/static/array.js`) | **PROVEN** via GHA server access log (run 49125630223, `0_cold-font (live).txt` lines 162/168/174: `GET /r/static/array.js HTTP/1.1 404`) | local 404 = code-level inference only (same fixture dir + same SimpleHTTPRequestHandler, no local HTTP access log saved) |"""),
    ("**PROVEN** parity: Firefox build identity, fixture bytes, startup args, profiler features,\nno-BiDi harness. **NOT RUN**: OS-file-cache-cold / fresh VM snapshot.",
     """**PROVEN** parity: Firefox xul.dll build identity (breakpadId), fixture byte hash, startup
args, effective profiler features, no-BiDi harness, OS build number (26300). **NOT PROVEN /
DIFFERENT**: runner hardware and installed-font set (GHA `windows-latest` VM vs this host),
DirectWrite/font-cache state, and OS cache state (**NOT RUN**: fresh-VM cold vs warm local).
Do not claim all non-cache factors match."""),
]
for old, new in reps:
    if old not in t:
        raise SystemExit("missing: " + old[:70])
    t = t.replace(old, new, 1)
P.write_text(t, encoding="utf-8")
print("parity table updated")

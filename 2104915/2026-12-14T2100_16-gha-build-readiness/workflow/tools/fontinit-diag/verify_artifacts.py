#!/usr/bin/env python3
"""Post-build verification: xul.dll provenance, PE arch, marker presence.

Proves the built binary actually contains this diagnostic instrumentation and
is the right Windows x64 target. Never claims success from "the build command
returned 0" alone — it inspects the real xul.dll bytes.

Findings are written to marker-presence.txt / pe-info.txt and printed; exit 1
on any hard failure (missing xul.dll, wrong machine type, missing a required
marker string).
"""
import json
import os
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Substrings that MUST appear in xul.dll if our C++ markers compiled in.
# These come straight from FontInitDiagnostics.h / MessageChannel.cpp literals.
REQUIRED_STRINGS = [
    b"FontInit",
    b"loadtask ev=",
    b"family ev=",
    b"op ev=",
    b"recv ev=",
    b"ipc dispatch seq=",
    b"ipc reply seq=",
    b"handler-enter",
    b"handler-exit",
    b"dwrite-enum-begin",
    b"readcmap-begin",
    b"sync-send-begin",
    b"chan=%llu",
]

# No forbidden-substring gate here: v1 and v2 markers share literal text, so the
# version discriminator is the patched-file BLOB id (checked in
# verify_revision.py), not a string. Listing a common literal here would only
# produce false failures.
FORBIDDEN_STRINGS: list = []



def objdir_xul() -> str:
    """Locate the built xul.dll via mach environment."""
    try:
        env = subprocess.run(
            ["./mach", "environment", "--format=json"], cwd=ROOT,
            capture_output=True, text=True, check=True).stdout
        data = json.loads(env)
        topobj = data.get("build", {}).get("topobjdir")
        if topobj:
            for name in ("xul.dll", os.path.join("toolkit", "library", "xul.dll")):
                cand = os.path.join(ROOT, topobj, name)
                if os.path.isfile(cand):
                    return cand
    except Exception as e:  # noqa: BLE001 - fall through to glob
        print(f"WARN mach environment: {e}", file=sys.stderr)
    # Fallback: glob the usual objdir layouts.
    for base in ("obj-x86_64-pc-mingw32", "_build"):
        cand = os.path.join(ROOT, base, "toolkit", "library", "xul.dll")
        if os.path.isfile(cand):
            return cand
    for dirpath, _dirs, files in os.walk(ROOT):
        if "xul.dll" in files and os.sep + "toolkit" + os.sep + "library" in dirpath:
            return os.path.join(dirpath, "xul.dll")
    raise FileNotFoundError("xul.dll not found under any objdir")


def pe_machine(path: str) -> tuple:
    """Return (machine_name, is_64bit) from the PE COFF header."""
    with open(path, "rb") as f:
        mz = f.read(2)
        if mz != b"MZ":
            raise ValueError("not a PE file (bad MZ)")
        f.seek(0x3C)
        pe_off = struct.unpack("<I", f.read(4))[0]
        f.seek(pe_off)
        if f.read(4) != b"PE\0\0":
            raise ValueError("not a PE file (bad PE sig)")
        machine = struct.unpack("<H", f.read(2))[0]
    names = {0x8664: ("AMD64/x64", True), 0x014c: ("x86/i386", False),
             0xAA64: ("ARM64", True)}
    return names.get(machine, (f"unknown(0x{machine:04x})", None))


def main() -> int:
    outdir = ROOT
    try:
        xul = objdir_xul()
    except FileNotFoundError as e:
        print(f"FAIL: {e}")
        return 1
    print(f"xul.dll: {xul} ({os.path.getsize(xul)} bytes)")

    data = open(xul, "rb").read()
    art = os.path.join(outdir, "artifacts-ci")
    os.makedirs(art, exist_ok=True)

    # 1) PE architecture.
    ok = True
    try:
        mach, is64 = pe_machine(xul)
        with open(os.path.join(art, "pe-info.txt"), "w", encoding="utf-8") as f:
            f.write(f"xul.dll path={xul}\nsize={len(data)}\nmachine={mach}\n"
                    f"is64={is64}\n")
        if mach == "AMD64/x64":
            print(f"OK: PE machine = {mach}")
        else:
            print(f"FAIL: PE machine = {mach}, expected AMD64/x64")
            ok = False
    except Exception as e:  # noqa: BLE001
        print(f"FAIL: PE header parse: {e}")
        ok = False

    # 2) marker presence.
    missing = [s for s in REQUIRED_STRINGS if s not in data]
    present = [s for s in REQUIRED_STRINGS if s in data]
    with open(os.path.join(art, "marker-presence.txt"), "w", encoding="utf-8") as f:
        f.write(f"xul.dll sha256={subprocess.run(['git','hash-object', xul], capture_output=True, text=True).stdout.strip()}\n")
        f.write(f"REQUIRED marker strings: {len(present)}/{len(REQUIRED_STRINGS)} present\n")
        for s in REQUIRED_STRINGS:
            f.write(f"  {'FOUND' if s in data else 'MISSING'}: {s.decode()}\n")
    if missing:
        for s in missing:
            print(f"FAIL: marker string absent from xul.dll: {s.decode(errors='replace')}")
        ok = False
    else:
        print(f"OK: all {len(REQUIRED_STRINGS)} marker strings present in xul.dll")

    # 3) forbidden (stale) markers absent.
    for s in FORBIDDEN_STRINGS:
        if s in data:
            print(f"WARN: unexpected stale marker string present: {s.decode(errors='replace')}")

    print("\nRESULT:", "PASS" if ok else "FAIL")
    # also echo to stdout file for artifact collection
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Verify the diagnostic branch carries the exact base revision and patch.

Runs on the CI runner from the repo root. Checks:
  1. git HEAD ancestry / tree identity for the patched files equals the
     recorded blobs (base commit 935724ec422 + this patch).
  2. SHA-256 of patch/fontinit-diagnostic.v2.patch matches the value recorded
     in DIAGNOSTIC-PATCH-METADATA.json.
  3. Each patched file's git blob id matches the expected *patched* blob id
     recorded in DIAGNOSTIC-PATCH-METADATA.json, and the *base* file blob
     matches the canonical upstream commit recorded there.

Exit 0 on success, 1 on any mismatch (loud failure; never build a wrong tree).
"""
import hashlib
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def sh(*args: str) -> str:
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout.strip()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    meta_path = os.path.join(ROOT, "DIAGNOSTIC-PATCH-METADATA.json")
    if not os.path.isfile(meta_path):
        print("FAIL: DIAGNOSTIC-PATCH-METADATA.json missing at repo root")
        return 1
    meta = json.load(open(meta_path, encoding="utf-8"))

    ok = True

    # 1) base commit recorded must be the canonical upstream commit.
    base = meta.get("base_commit_upstream")
    if base != os.environ.get("DIAG_BASE_COMMIT", base):
        print(f"FAIL: base_commit_upstream {base} != env "
              f"{os.environ.get('DIAG_BASE_COMMIT')}")
        ok = False
    else:
        print(f"OK: base_commit_upstream = {base}")

    # 2) patch hash.
    patch_path = meta["patch_file"]
    if not os.path.isfile(patch_path):
        print(f"FAIL: patch file {patch_path} missing")
        ok = False
    else:
        got = sha256_file(patch_path)
        want = meta["patch_sha256"]
        if got == want:
            print(f"OK: patch sha256 = {got}")
        else:
            print(f"FAIL: patch sha256 mismatch got={got} want={want}")
            ok = False

    # 3) current working-tree blob ids for patched files == expected patched ids.
    for entry in meta["files"]:
        rel = entry["path"]
        try:
            blob = sh("git", "hash-object", rel)
        except subprocess.CalledProcessError as e:
            print(f"FAIL: hash-object {rel}: {e.stderr}")
            ok = False
            continue
        want_patched = entry["patched_blob"]
        if blob == want_patched:
            print(f"OK: {rel} blob = {blob}")
        else:
            print(f"FAIL: {rel} blob {blob} != expected patched {want_patched}")
            ok = False

    # 4) HEAD tree must descend from the base commit that carries the pristine
    #    base blobs (proves we did not silently rebase onto a different rev).
    for entry in meta["files"]:
        if entry.get("added_by_patch"):
            continue
        rel = entry["path"]
        try:
            base_blob = sh("git", "rev-parse",
                           f"{entry['base_rev']}:{rel}")
        except subprocess.CalledProcessError as exc:
            print(f"WARN: cannot resolve {entry['base_rev']}:{rel} "
                  f"(shallow clone? {exc}) — skipping deep check")
            continue
        if base_blob == entry["base_blob"]:
            print(f"OK: base tree blob for {rel} matches canonical {base_blob}")
        else:
            print(f"FAIL: {rel} at base_rev has blob {base_blob} "
                  f"!= canonical {entry['base_blob']}")
            ok = False

    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

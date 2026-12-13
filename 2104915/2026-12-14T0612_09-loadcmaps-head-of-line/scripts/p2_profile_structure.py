#!/usr/bin/env python3
"""Read-only inspection of raw profile structure: processes, threads, marker schemas.

Writes JSON to analysis/profile-structure.json.
"""
import hashlib
import json
from collections import Counter
from pathlib import Path

PROFILE = Path(
    "S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/"
    "gha-results/49125630223/font-cold-live/profile-cold_live_1.json"
)
OUT = Path(
    "S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/"
    "profile-structure.json"
)


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def marker_name_schema(markers):
    """Return (schema, name_index, data_index) for a markers table."""
    if not isinstance(markers, dict) or "data" not in markers:
        return None, None, None
    schema = markers.get("schema") or {}
    return schema, schema.get("name"), schema.get("data")


def summarize_thread(label, thread):
    m = thread.get("markers")
    schema, name_i, data_i = marker_name_schema(m) if isinstance(m, dict) else (None, None, None)
    st = thread.get("stringTable") or []
    counts = Counter()
    if isinstance(m, dict) and "data" in m and isinstance(name_i, int):
        for row in m["data"]:
            if not isinstance(row, list) or name_i >= len(row):
                continue
            idx = row[name_i]
            nm = st[idx] if isinstance(idx, int) and 0 <= idx < len(st) else str(idx)
            counts[nm] += 1
    return {
        "label": label,
        "name": thread.get("name"),
        "pid": thread.get("pid"),
        "tid": thread.get("tid"),
        "registerTime": thread.get("registerTime"),
        "marker_schema": schema,
        "marker_count": len(m["data"]) if isinstance(m, dict) and isinstance(m.get("data"), list) else 0,
        "marker_names_top": counts.most_common(15),
        "stringTable_len": len(st),
    }


def summarize_process(label, proc):
    meta = proc.get("meta") or {}
    threads = [summarize_thread(f"{label}/t{ti}:{t.get('name')}:{t.get('pid')}", t)
               for ti, t in enumerate(proc.get("threads") or [])]
    return {
        "label": label,
        "meta": meta,
        "thread_count": len(threads),
        "threads": threads,
    }


def main() -> None:
    raw = PROFILE.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    d = json.loads(raw.decode("utf-8"))

    result = {
        "profile": str(PROFILE),
        "sha256": sha,
        "bytes": len(raw),
        "top_level_keys": sorted(d.keys()),
        "meta_keys": sorted((d.get("meta") or {}).keys()),
        "meta": d.get("meta"),
        "main_thread_markers": None,
        "processes": [],
    }

    # Top-level threads array (does this profile have one?)
    top_threads = d.get("threads") or []
    result["top_level_threads"] = [summarize_thread(f"top{ti}:{t.get('name')}:{t.get('pid')}", t)
                                   for ti, t in enumerate(top_threads)]

    for pi, p in enumerate(d.get("processes") or []):
        result["processes"].append(summarize_process(f"proc{pi}", p))

    OUT.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("wrote", OUT)
    print("sha256", sha)
    print("top-level keys:", sorted(d.keys()))
    print("meta:", json.dumps({k: v for k, v in (d.get("meta") or {}).items()
                               if k in ("interval", "startTime", "processType", "product",
                                        "oscpu", "platform", "version", "abi", "configuration",
                                        "symbolicationNotSupported", "updateChannel")}, indent=1)[:2000])
    print("top-level threads:", len(top_threads), "processes:", len(d.get("processes") or []))
    for p in result["processes"]:
        print(" process", p["label"], "meta=", json.dumps({k: p["meta"].get(k) for k in
              ("pid", "processType", "startTime", "parent", "isMainProcess", "appVersion",
               "platform", "product") if k in p["meta"]}))
        for t in p["threads"]:
            print("   thread", t["name"], "pid", t["pid"], "markers", t["marker_count"],
                  "schema", json.dumps(t["marker_schema"]), "top", t["marker_names_top"][:5])


if __name__ == "__main__":
    main()

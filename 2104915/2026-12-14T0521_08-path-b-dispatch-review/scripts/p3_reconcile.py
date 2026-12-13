#!/usr/bin/env python3
"""P3: numeric reconciliation of parent CPU sums and ReadCMAP sample counts."""
import json
from collections import Counter
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")
TIMELINE = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation/analysis/p2-dispatch-timeline.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation/analysis/p3-numeric-reconciliation.json")
SYMS = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-parent-symbols.json")


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    timeline = json.loads(TIMELINE.read_text(encoding="utf-8"))
    syms = json.loads(SYMS.read_text(encoding="utf-8"))
    parent = next(t for t in d["threads"] if t.get("name") == "GeckoMain" and t.get("processType") == "default")

    ft_s, ft_d = col(parent["frameTable"])
    st_s, st_d = col(parent["stackTable"])
    loc_i, impl_i = ft_s.get("location", 0), ft_s.get("implementation", 3)

    def s(i):
        return parent["stringTable"][i] if isinstance(i, int) and 0 <= i < len(parent["stringTable"]) else i

    def frames(si, limit=200):
        out, seen = [], set()
        while isinstance(si, int) and 0 <= si < len(st_d) and si not in seen and len(out) < limit:
            seen.add(si)
            row = st_d[si]
            fi = row[st_s.get("frame", 1)]
            frow = ft_d[fi]
            impl = frow[impl_i] if impl_i < len(frow) else None
            loc = s(frow[loc_i]) if loc_i < len(frow) else None
            if impl is None and isinstance(loc, str) and loc.startswith("0x"):
                loc = syms.get(loc, loc)
            out.append(str(loc))
            si = row[st_s.get("prefix", 0)]
        return out

    sam_s, sam_d = col(parent["samples"])
    time_i, stack_i, cpu_i = sam_s.get("time", 1), sam_s.get("stack", 0), sam_s.get("threadCPUDelta")

    # 1) ReadCMAP unique sample counting
    readcmap_unique = 0
    createface_unique = 0
    both_unique = 0
    readcmap_frame_occurrences = 0
    first_match = Counter()
    times = []
    for r in sam_d:
        if not isinstance(r, list) or len(r) <= time_i:
            continue
        fr = frames(r[stack_i])
        text = " | ".join(fr)
        has_rc = "gfxDWriteFontEntry::ReadCMAP" in text
        has_cf = "gfxDWriteFontEntry::CreateFontFace" in text
        if has_rc:
            readcmap_unique += 1
            times.append(r[time_i])
            readcmap_frame_occurrences += sum(1 for x in fr if "gfxDWriteFontEntry::ReadCMAP" in x)
        if has_cf:
            createface_unique += 1
        if has_rc and has_cf:
            both_unique += 1
        # first font function in stack (leaf->root)
        first = next((x for x in fr if any(k in x for k in ("ReadCMAP", "CreateFontFace", "CreateFontInstance", "CopyFontTable"))), None)
        if first:
            key = "ReadCMAP" if "ReadCMAP" in first else "CreateFontFace" if "CreateFontFace" in first else "Other"
            first_match[key] += 1

    # 2) CPU sums: old unaligned windows vs aligned dispatch/handler windows
    def cpu_between(a, b):
        total = 0.0
        n = 0
        zero = 0
        for r in sam_d:
            if not isinstance(r, list) or len(r) <= time_i:
                continue
            tm = r[time_i]
            if not isinstance(tm, (int, float)) or not (a <= tm <= b):
                continue
            n += 1
            v = r[cpu_i] if cpu_i is not None and cpu_i < len(r) else None
            if isinstance(v, (int, float)) and v > 0:
                total += v / 1e6
            else:
                zero += 1
        return {"samples": n, "cpu_ms": total, "zero_or_missing_cpu": zero}

    old = {}
    new = {}
    for rec in timeline["transactions"]:
        idx = rec["tx"]
        # old: unaligned content-timestamp windows against parent samples
        old[f"tx{idx}"] = cpu_between(rec["content_start"], rec["content_end"])
        # new: parent-local aligned sub-windows
        t2, t4, t8 = rec["parent_transferEnd_T2"], rec["parent_dispatch_T4"], rec["parent_reply_T8"]
        new[f"tx{idx}"] = {
            "dispatch": cpu_between(t2, t4) if t2 is not None and t4 is not None else None,
            "handler": cpu_between(t4, t8) if t4 is not None and t8 is not None else None,
        }
    old_sum = sum(v["cpu_ms"] for v in old.values())
    new_dispatch_sum = sum(v["dispatch"]["cpu_ms"] for v in new.values() if v["dispatch"])
    new_handler_sum = sum(v["handler"]["cpu_ms"] for v in new.values() if v["handler"])
    old_without_tx1 = old_sum - old["tx1"]["cpu_ms"]

    result = {
        "readcmap": {
            "unique_samples_with_frame": readcmap_unique,
            "frame_occurrences_in_stacks": readcmap_frame_occurrences,
            "samples_with_both_readcmap_and_createface": both_unique,
            "samples_with_createface": createface_unique,
            "first_font_function": dict(first_match),
            "time_range": [min(times), max(times)] if times else None,
        },
        "cpu_old_unaligned": old,
        "cpu_old_unaligned_sum": old_sum,
        "cpu_old_without_tx1": old_without_tx1,
        "cpu_new_aligned": new,
        "cpu_new_dispatch_sum": new_dispatch_sum,
        "cpu_new_handler_sum": new_handler_sum,
    }
    OUT.write_text(json.dumps(result, indent=1), encoding="utf-8")

    print("=== ReadCMAP counting ===")
    print(f"  unique parent GeckoMain samples containing 'gfxDWriteFontEntry::ReadCMAP': {readcmap_unique}")
    print(f"  frame occurrences in those stacks: {readcmap_frame_occurrences}")
    print(f"  samples containing both ReadCMAP and CreateFontFace: {both_unique}")
    print(f"  samples containing CreateFontFace: {createface_unique}")
    print(f"  first font function among (ReadCMAP/CreateFontFace/CreateFontInstance/CopyFontTable): {dict(first_match)}")
    print(f"  time range: {result['readcmap']['time_range']}")
    print("\n=== CPU sums: OLD (unaligned content-clock windows vs parent samples) ===")
    for k, v in old.items():
        print(f"  {k}: samples={v['samples']} cpu={v['cpu_ms']:.3f} ms (zero/missing cpu samples={v['zero_or_missing_cpu']})")
    print(f"  SUM old = {old_sum:.3f} ms ; without tx1 = {old_without_tx1:.3f} ms")
    print("\n=== CPU sums: NEW (aligned parent-local windows) ===")
    for k, v in new.items():
        d0 = v["dispatch"]
        h0 = v["handler"]
        print(f"  {k}: dispatch {d0['cpu_ms']:.3f} ms/{d0['samples']} samples ; handler {(h0['cpu_ms'] if h0 else 0):.3f} ms/{(h0['samples'] if h0 else 0)} samples")
    print(f"  SUM dispatch = {new_dispatch_sum:.3f} ms ; SUM handler = {new_handler_sum:.3f} ms")
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()

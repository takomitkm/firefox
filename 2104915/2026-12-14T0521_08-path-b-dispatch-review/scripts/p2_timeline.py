#!/usr/bin/env python3
"""P2/P0 core: exact parent-side IPC dispatch timeline per transaction + parent sample attribution
inside dispatch-delay [T2,T4] and handler [T4,T8] windows (all in parent-local clock)."""
import json
from collections import Counter
from pathlib import Path

P = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json")
SYMS = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis/phaseA-parent-symbols.json")
OUT = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-dispatch-investigation/analysis/p2-dispatch-timeline.json")


def col(c):
    return (c["schema"], c["data"]) if isinstance(c, dict) and "data" in c else (c, c)


def main() -> None:
    d = json.loads(P.read_text(encoding="utf-8"))
    syms = json.loads(SYMS.read_text(encoding="utf-8"))

    def s(t, i):
        st = t["stringTable"]
        return st[i] if isinstance(i, int) and 0 <= i < len(st) else i

    # content-side transaction intervals (child clock)
    content_t = None
    content_ivs = []
    for p in d["processes"]:
        for t in p.get("threads", []):
            m = t.get("markers")
            if not isinstance(m, dict) or "data" not in m:
                continue
            schm = m["schema"]
            ss, es = [], []
            for r in m["data"]:
                if not isinstance(r, list):
                    continue
                if s(t, r[schm.get("name", 0)]) != "PContent::Msg_InitializeFamily":
                    continue
                ph = r[schm.get("phase", 3)]
                ts = r[schm.get("startTime", 1)] if ph == 2 else r[schm.get("endTime", 2)] if ph == 3 else None
                if isinstance(ts, (int, float)) and ts > 0:
                    (ss if ph == 2 else es).append(ts)
            if ss and es:
                ss.sort(); es.sort()
                content_ivs = [(ss[i], es[i]) for i in range(min(len(ss), len(es)))]
                content_t = t
                break
        if content_ivs:
            break

    # content-side IPC endpoint markers (same thread) with seqnos
    csch = content_t["markers"]
    cn, cd = csch["schema"].get("name", 0), csch["schema"].get("data", 5)
    content_ipc = []
    for r in content_t["markers"]["data"]:
        if not isinstance(r, list):
            continue
        if s(content_t, r[cn]) != "IPC":
            continue
        data = r[cd] if cd < len(r) else None
        if isinstance(data, dict) and "InitializeFamily" in str(data.get("messageType")):
            content_ipc.append(data)

    parent = next(t for t in d["threads"] if t.get("name") == "GeckoMain" and t.get("processType") == "default")
    psch = parent["markers"]
    pn, pd = psch["schema"].get("name", 0), psch["schema"].get("data", 5)
    parent_ipc = []
    for r in parent["markers"]["data"]:
        if not isinstance(r, list):
            continue
        if s(parent, r[pn]) != "IPC":
            continue
        data = r[pd] if pd < len(r) else None
        if isinstance(data, dict) and "InitializeFamily" in str(data.get("messageType")):
            parent_ipc.append(data)

    # group parent markers by seqno
    by_seqno = {}
    for data in parent_ipc:
        seq = data.get("messageSeqno")
        by_seqno.setdefault(seq, []).append(data)

    print("=== parent-side timeline per transaction (parent-local clock) ===")
    result = {"transactions": []}
    content_seqnos = sorted({data["messageSeqno"] for data in content_ipc if data.get("messageSeqno") is not None})
    print("content seqnos:", content_seqnos)
    for idx, (c0, c1) in enumerate(content_ivs, 1):
        # match content seqno by order of sending endpoints
        sends = sorted([x for x in content_ipc if x.get("direction") == "sending" and x.get("phase") == "endpoint"], key=lambda x: x["startTime"])
        if idx - 1 >= len(sends):
            continue
        seq = sends[idx - 1]["messageSeqno"]
        rows = by_seqno.get(seq, [])
        recv = [x for x in rows if x.get("direction") == "receiving"]
        t2 = min([x["startTime"] for x in recv if x.get("phase") == "transferEnd"], default=None)
        t2b = min([x["startTime"] for x in recv if x.get("phase") == "transferStart"], default=None)
        t4 = min([x["startTime"] for x in recv if x.get("phase") == "endpoint"], default=None)
        replies = [x for x in rows if x.get("direction") == "sending" and "Reply" in str(x.get("messageType"))]
        t8 = min([x["startTime"] for x in replies if x.get("phase") == "endpoint"], default=None)
        t8x = min([x["startTime"] for x in replies if x.get("phase") == "transferEnd"], default=None)
        rec = {"tx": idx, "seqno": seq, "content_start": c0, "content_end": c1, "content_dur": c1 - c0,
               "parent_transferStart": t2b, "parent_transferEnd_T2": t2, "parent_dispatch_T4": t4,
               "parent_reply_T8": t8, "parent_reply_transferEnd": t8x}
        rec["dispatch_delay_T2_T4"] = (t4 - t2) if (t2 is not None and t4 is not None) else None
        rec["handler_T4_T8"] = (t8 - t4) if (t4 is not None and t8 is not None) else None
        rec["wire_before_T2"] = (t2 - (c0 + 0)) if False else None
        result["transactions"].append(rec)
        print(f"tx{idx} seq={seq}: content={c0:.3f}-{c1:.3f} ({c1-c0:.3f} ms) | parent T2(transferEnd)={t2} T4(dispatch)={t4} T8(reply)={t8}")
        if rec["dispatch_delay_T2_T4"] is not None and rec["handler_T4_T8"] is not None:
            print(f"      T2->T4 dispatch/queue delay = {rec['dispatch_delay_T2_T4']:.4f} ms ; T4->T8 handler = {rec['handler_T4_T8']:.4f} ms")

    # parent samples: classify in sub-windows
    ft_s, ft_d = col(parent["frameTable"])
    st_s, st_d = col(parent["stackTable"])
    loc_i, impl_i = ft_s.get("location", 0), ft_s.get("implementation", 3)

    def js_url(loc):
        if not isinstance(loc, str):
            return None
        if loc.startswith("self-hosted"):
            return "self-hosted"
        for marker in ("resource://", "moz-src://", "chrome://", "moz-extension://", "http://", "https://"):
            pos = loc.find(marker)
            if pos >= 0:
                tail = loc[pos:]
                return tail.split(":")[0] + ":" + tail.split(":")[1] if "://" in tail else tail
        return None

    def frames(si, limit=120):
        out, seen = [], set()
        while isinstance(si, int) and 0 <= si < len(st_d) and si not in seen and len(out) < limit:
            seen.add(si)
            row = st_d[si]
            fi = row[st_s.get("frame", 1)]
            frow = ft_d[fi]
            impl = frow[impl_i] if impl_i < len(frow) else None
            loc = s(parent, frow[loc_i]) if loc_i < len(frow) else None
            if impl is not None:
                out.append({"js": True, "loc": loc, "impl": s(parent, impl), "win": frow[2] if len(frow) > 2 else 0})
            else:
                nm = syms.get(loc, loc) if isinstance(loc, str) and loc.startswith("0x") else loc
                out.append({"js": False, "name": nm})
            si = row[st_s.get("prefix", 0)]
        return out

    FONT_KWS = ("InitializeFamily", "ReadCMAP", "gfxPlatformFontList", "gfxDWriteFont", "gfxWindowsPlatform",
                "DirectWrite", "DWrite", "AddFaces", "CreateFontFace", "CreateFontInstance", "HasVariationsInternal",
                "SharedFontList", "SetupFamilyCharMap", "LoadCmaps", "StartCmapLoading", "gfxFontEntry", "gfxFontFamily")

    def classify(fr):
        text = " | ".join((f.get("name") or f.get("loc") or "") for f in fr)
        if any(k in text for k in FONT_KWS):
            return "font"
        if any(k in text for k in ("js::frontend::", "js::Interpret", "js::jit::", "BytecodeEmitter", "JSScript::", "js::Native", "js::Call", "js::RunScript", "CompileGlobalScript")):
            return "js_engine"
        if any(f.get("js") for f in fr):
            return "js_frame"
        if "nsZipFind" in text or "_shexp_match" in text:
            return "zip_glob"
        if "ntdll" in text.lower() or "0x" in text and "unknown" in text:
            return "unknown"
        return "other"

    sam_s, sam_d = col(parent["samples"])
    time_i, stack_i, cpu_i = sam_s.get("time", 1), sam_s.get("stack", 0), sam_s.get("threadCPUDelta")

    def analyze_window(a, b):
        if a is None or b is None or b < a:
            return None
        rows = [r for r in sam_d if isinstance(r, list) and len(r) > time_i and isinstance(r[time_i], (int, float)) and a <= r[time_i] <= b]
        cats = Counter()
        cpu = 0.0
        font_samples = []
        js_urls = Counter()
        js_funcs = Counter()
        leaves = Counter()
        for r in rows:
            fr = frames(r[stack_i])
            cat = classify(fr)
            cats[cat] += 1
            if fr:
                leaves[(fr[0].get("name") or fr[0].get("loc") or "?")[:90]] += 1
            for f in fr:
                if f.get("js"):
                    js_urls[js_url(f.get("loc")) or "unparsed"] += 1
                    js_funcs[(f.get("loc") or "?")[:110]] += 1
            if isinstance(r[cpu_i], (int, float)) and r[cpu_i] > 0:
                cpu += r[cpu_i] / 1e6
            if cat == "font":
                font_samples.append({"time": r[time_i], "stack": [x.get("name") or x.get("loc") for x in fr[:14]]})
        return {"start": a, "end": b, "samples": len(rows), "cpu_ms": cpu, "categories": dict(cats),
                "font_sample_count": len(font_samples), "font_samples": font_samples[:8],
                "top_js_urls": js_urls.most_common(10), "top_js_funcs": js_funcs.most_common(10),
                "top_leaves": leaves.most_common(10)}

    print("\n=== parent sample attribution in dispatch-delay and handler windows ===")
    for rec in result["transactions"]:
        t2, t4, t8 = rec["parent_transferEnd_T2"], rec["parent_dispatch_T4"], rec["parent_reply_T8"]
        rec["dispatch_window_analysis"] = analyze_window(t2, t4)
        rec["handler_window_analysis"] = analyze_window(t4, t8)
        for key, label in (("dispatch_window_analysis", "T2->T4 dispatch delay"), ("handler_window_analysis", "T4->T8 handler")):
            w = rec[key]
            if not w:
                continue
            print(f"\ntx{rec['tx']} {label} [{w['start']:.3f},{w['end']:.3f}] dur={w['end']-w['start']:.3f} ms samples={w['samples']} cpu={w['cpu_ms']:.3f} ms")
            print("   categories:", w["categories"], "font_samples:", w["font_sample_count"])
            print("   top leaves:", [(k, v) for k, v in w["top_leaves"][:5]])
            if w["top_js_urls"]:
                print("   js urls:", w["top_js_urls"][:5])

    OUT.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()

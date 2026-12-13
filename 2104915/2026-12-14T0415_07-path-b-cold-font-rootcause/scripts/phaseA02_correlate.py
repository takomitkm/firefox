#!/usr/bin/env python3
"""Phase A: exact IPC intervals from raw markers + per-transaction parent sample attribution.

Outputs:
  analysis/phaseA-exact-intervals.json
  analysis/phaseA-parent-correlation.json
  analysis/phaseA-parent-symbols.json
"""
import json
import time
import urllib.request
from collections import Counter
from pathlib import Path

BASE = Path("S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live")
OUTD = Path("S:/apps/llm/agentwork/.tmp/fontipc-path-b-investigation/analysis")
MARKER = "PContent::Msg_InitializeFamily"
PROXY = urllib.request.ProxyHandler({"http": "http://127.0.0.1:7897", "https": "http://127.0.0.1:7897"})
OPENER = urllib.request.build_opener(PROXY)
SYM_URL = "https://symbolication.services.mozilla.com/symbolicate/v5"
SYM_CACHE = OUTD / "phaseA-parent-symbols.json"


def symbolize(addrs, bid, base):
    """addrs are absolute addresses; API needs module-relative offsets."""
    out = {}
    for i in range(0, len(addrs), 150):
        chunk = addrs[i:i + 150]
        offsets = [a - base for a in chunk]
        body = {"jobs": [{"memoryMap": [["xul.pdb", bid]], "stacks": [[[0, o] for o in offsets]]}]}
        req = urllib.request.Request(SYM_URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        for attempt in range(5):
            try:
                r = OPENER.open(req, timeout=120)
                frames = json.loads(r.read())["results"][0]["stacks"][0]
                for a, f in zip(chunk, frames):
                    out[hex(a)] = f.get("function", "?") if isinstance(f, dict) else (f if isinstance(f, str) else "?")
                    if isinstance(f, dict) and f.get("inlines"):
                        out[hex(a)] += " <- " + " <- ".join(x.get("function", "?") for x in f["inlines"])
                break
            except Exception as e:
                if attempt == 4:
                    print(f"  symbolization chunk failed: {e}")
                else:
                    time.sleep(2)
    return out


def load_symcache():
    if SYM_CACHE.exists():
        return json.loads(SYM_CACHE.read_text(encoding="utf-8"))
    return {}


def save_symcache(cache):
    SYM_CACHE.write_text(json.dumps(cache, indent=1), encoding="utf-8")


def col(c):
    if isinstance(c, dict) and "data" in c:
        return c["schema"], c["data"]
    return c, c


def intervals_for_thread(t):
    strings = t.get("stringTable", [])
    mk = t.get("markers")
    if not isinstance(mk, dict) or "data" not in mk:
        return []
    mks = mk["schema"]
    n_i, s_i, e_i, ph_i = mks.get("name", 0), mks.get("startTime", 1), mks.get("endTime", 2), mks.get("phase", 3)
    starts, ends = [], []
    for row in mk["data"]:
        if not isinstance(row, list) or len(row) <= ph_i:
            continue
        ni = row[n_i]
        nm = strings[ni] if isinstance(ni, int) and 0 <= ni < len(strings) else str(ni)
        if nm != MARKER:
            continue
        ph = row[ph_i]
        # SplitStackMarker pair: phase 2 (start) stores timestamp in startTime;
        # phase 3 (end) stores timestamp in endTime (startTime is 0).
        ts = row[s_i] if ph == 2 else row[e_i] if ph == 3 else None
        if not isinstance(ts, (int, float)) or ts <= 0:
            continue
        (starts if ph == 2 else ends).append(ts)
    starts.sort()
    ends.sort()
    n = min(len(starts), len(ends))
    return [{"index": i + 1, "start": starts[i], "end": ends[i], "duration": ends[i] - starts[i]} for i in range(n)]


def stack_frames(t, si, limit=300):
    ft = t["frameTable"]
    fs, fdata = col(ft)
    stk = t["stackTable"]
    ss, sdata = col(stk)
    strings = t["stringTable"]
    fi_idx = ss.get("frame", 1)
    prefix_idx = ss.get("prefix", 0)
    loc_idx = fs.get("location", 0)
    out = []
    seen = set()
    while si is not None and isinstance(si, int) and 0 <= si < len(sdata) and si not in seen and len(out) < limit:
        seen.add(si)
        row = sdata[si]
        fi = row[fi_idx]
        if isinstance(fi, int) and 0 <= fi < len(fdata):
            loc = fdata[fi][loc_idx]
            out.append(strings[loc] if isinstance(loc, int) and 0 <= loc < len(strings) else str(loc))
        si = row[prefix_idx]
    return out  # leaf first


def classify(frames):
    text = " | ".join(frames)
    tags = []
    if "InitializeFamily" in text:
        tags.append("InitializeFamily")
    if "ReadCMAP" in text or "ReadCmap" in text or "readCMAP" in text:
        tags.append("ReadCMAP")
    for k in ("AddFaces", "gfxPlatformFontList", "SharedFontList", "FontList", "DirectWrite", "DWrite", "FontFace", "cmap", "Cmap", "CMAP"):
        if k in text:
            tags.append(k)
    return tags


def main():
    symcache = load_symcache()
    all_intervals = {}
    correlations = {}

    for name in ("profile-cold_live_1.json", "profile-cold_live_2.json", "profile-cold_live_3.json"):
        path = BASE / name
        prof = json.loads(path.read_text(encoding="utf-8"))
        print(f"processing {name}", flush=True)

        # content process with markers
        content_proc = None
        content_ti = None
        content_t = None
        cintervals = []
        for pi, p in enumerate(prof["processes"]):
            for ti, t in enumerate(p.get("threads", [])):
                iv = intervals_for_thread(t)
                if iv:
                    content_proc, content_ti, content_t, cintervals = pi, ti, t, iv
                    break
            if content_proc is not None:
                break
        if not cintervals:
            print("  no intervals found")
            continue
        all_intervals[name] = {
            "content_proc": content_proc, "content_tid": content_t["pid"],
            "intervals": cintervals,
        }
        print("  intervals:", [(round(x["duration"], 3)) for x in cintervals], flush=True)

        # parent = top-level threads with processType=default
        parent_threads = [(i, t) for i, t in enumerate(prof.get("threads", [])) if t.get("processType") == "default"]
        parent_pid = parent_threads[0][1].get("pid") if parent_threads else None

        # libs for xul
        xul = next((l for l in prof.get("libs", []) if l["name"] == "xul.dll"), None)
        bid = xul["breakpadId"] if xul else ""
        base = xul["start"] if xul else 0

        def resolve(fr):
            if isinstance(fr, str) and fr.startswith("0x"):
                return symcache.get(fr, fr)
            return fr

        # Gather parent samples in all windows (transaction + before + after)
        windows = []
        for iv in cintervals:
            s, e, d = iv["start"], iv["end"], iv["duration"]
            windows.append({"label": f"tx{iv['index']}", "kind": "transaction", "start": s, "end": e})
            windows.append({"label": f"tx{iv['index']}_before", "kind": "before", "start": s - d, "end": s})
            windows.append({"label": f"tx{iv['index']}_after", "kind": "after", "start": e, "end": e + d})

        # collect all raw frame strings needing symbolization in windows
        need = set()
        window_samples = {}
        for pti, t in parent_threads:
            sam = t.get("samples")
            if not isinstance(sam, dict) or "data" not in sam:
                continue
            ss = sam["schema"]
            time_i = ss.get("time", 1)
            stack_i = ss.get("stack", 0)
            cpu_i = ss.get("threadCPUDelta", None)
            for w in windows:
                key = (pti, w["label"])
                samples = []
                for row in sam["data"]:
                    if not isinstance(row, list) or len(row) <= time_i:
                        continue
                    tm = row[time_i]
                    if not isinstance(tm, (int, float)) or not (w["start"] <= tm <= w["end"]):
                        continue
                    si = row[stack_i] if stack_i < len(row) else None
                    cpu = row[cpu_i] if cpu_i is not None and cpu_i < len(row) else None
                    frames = stack_frames(t, si)
                    for fr in frames:
                        if isinstance(fr, str) and fr.startswith("0x"):
                            a = int(fr, 16)
                            if base <= a < base + 0x30000000:
                                need.add(a)
                    samples.append({"time": tm, "cpu_delta": cpu, "frames": frames})
                window_samples[key] = samples
        print(f"  need symbolize {len(need)} xul addresses", flush=True)
        todo = sorted(a for a in need if hex(a) not in symcache)
        if todo:
            print(f"  fetching {len(todo)} new symbols", flush=True)
            symcache.update(symbolize(todo, bid, base))
            save_symcache(symcache)

        # summarize
        result = {"profile": name, "parent_pid": parent_pid, "content_pid": content_t["pid"], "transactions": []}
        for iv in cintervals:
            entry = dict(iv)
            for kind in ("transaction", "before", "after"):
                label = f"tx{iv['index']}" if kind == "transaction" else f"tx{iv['index']}_{kind}"
                pti_data = {}
                for pti, t in parent_threads:
                    samples = window_samples.get((pti, label), [])
                    leaf = Counter()
                    incl = Counter()
                    taghits = Counter()
                    cpu = 0
                    for smp in samples:
                        frames = [resolve(f) for f in smp["frames"]]
                        if frames:
                            leaf[frames[0]] += 1
                        for f in set(frames):
                            incl[f] += 1
                        for tag in classify(frames):
                            taghits[tag] += 1
                        if isinstance(smp["cpu_delta"], (int, float)) and smp["cpu_delta"] > 0:
                            cpu += smp["cpu_delta"]
                    pti_data[t["name"]] = {
                        "samples": len(samples),
                        "cpu_delta_ns": cpu,
                        "leaf_top": leaf.most_common(8),
                        "inclusive_font_hits": {k: v for k, v in incl.items() if any(x in k for x in ("InitializeFamily", "ReadCMAP", "ReadCmap", "cmap", "Cmap", "CMAP", "FontList", "DirectWrite", "DWrite", "AddFaces", "FontFace"))},
                        "tag_hits": dict(taghits),
                    }
                entry[kind] = pti_data
            result["transactions"].append(entry)
        correlations[name] = result

    (OUTD / "phaseA-exact-intervals.json").write_text(json.dumps(all_intervals, indent=1), encoding="utf-8")
    (OUTD / "phaseA-parent-correlation.json").write_text(json.dumps(correlations, indent=1), encoding="utf-8")
    print("DONE", flush=True)


if __name__ == "__main__":
    main()

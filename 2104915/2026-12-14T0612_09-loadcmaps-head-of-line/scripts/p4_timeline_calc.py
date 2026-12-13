#!/usr/bin/env python3
"""Compute validated IPC timeline: content intervals, seqno mapping, parent T2/T4/T8.

Reads analysis/validated-ipc-rows.json and writes analysis/validated-ipc-timeline.json.
"""
import json
from pathlib import Path

ROWS = Path(
    "S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/"
    "validated-ipc-rows.json"
)
OUT = Path(
    "S:/apps/llm/agentwork/.tmp/fontipc-loadcmaps-investigation/analysis/"
    "validated-ipc-timeline.json"
)
EXPECTED_SEQNOS = [-46, -50, -55, -57, -58, -59]


def get_mark(rows, message, phase, direction=None):
    hits = [r for r in rows
            if r["data"].get("messageType") == message
            and r["data"].get("phase") == phase
            and (direction is None or r["data"].get("direction") == direction)]
    if len(hits) != 1:
        raise AssertionError((message, phase, direction, len(hits)))
    return hits[0]


def fmt(n):
    return round(n, 4)


def main() -> None:
    d = json.loads(ROWS.read_text(encoding="utf-8"))
    seqs = d["seqnos"]
    if sorted(seqs) != sorted(EXPECTED_SEQNOS):
        raise AssertionError(seqs)

    # Parent profile meta.startTime and content profile meta.startTime are epoch ms (wall clock),
    # while each thread's marker times are relative ms since that process's startTime.
    parent_start = d["meta_parent_startTime"]
    # content process meta.startTime from profile-structure.json
    struct = json.loads(ROWS.parent.joinpath("profile-structure.json").read_text(encoding="utf-8"))
    content_start = struct["processes"][6]["meta"]["startTime"]
    offset = content_start - parent_start

    # Content named SplitStackMarker phase-2/phase-3 pairs (chronological).
    content_st = json.loads(ROWS.parent.joinpath("ipc-markers-all.json").read_text(encoding="utf-8"))
    named = [r for r in content_st["rows"]
             if r["pid"] == d["content_pid"]
             and r["name"] == "PContent::Msg_InitializeFamily"]
    starts = sorted([r["startTime"] for r in named if r["phase"] == 2])
    ends = sorted([r["endTime"] for r in named if r["phase"] == 3 and r["endTime"] > 0])
    if len(starts) != 6 or len(ends) != 6:
        raise AssertionError((starts, ends))

    result = {
        "profile": d["profile"],
        "sha256": d["sha256"],
        "parent_pid": d["parent_pid"],
        "content_pid": d["content_pid"],
        "parent_meta_startTime": parent_start,
        "content_meta_startTime": content_start,
        "content_startTime_minus_parent_ms": fmt(offset),
        "note_cross_process": (
            "Marker timestamps in each process are relative to that process's "
            "meta.startTime; parent-relative and content-relative marker times "
            "differ by ~1090.48 ms and must not be compared directly."
        ),
        "content_intervals_ms": [
            {"tx": i + 1, "phase2_start": a, "phase3_end": b,
             "duration": fmt(b - a)}
            for i, (a, b) in enumerate(zip(starts, ends))
        ],
        "expected_intervals_ms": [6.7076, 0.3730, 197.3563, 64.1709, 0.2102, 25.2270],
        "per_seqno": [],
    }

    provisional = {
        -55: {"T2": 1560.3652, "T4": 1757.4905, "d24": 197.1253},
        -57: {"T2": 1808.7946, "T4": 1872.8233, "d24": 64.0287},
    }

    for q in EXPECTED_SEQNOS:
        tx = d["transactions"][str(q)]
        crows = tx["content_ipc"]
        prows = tx["parent_ipc"]
        c_ep_send = get_mark(crows, "PContent::Msg_InitializeFamily", "endpoint", "sending")
        c_ts_send = get_mark(crows, "PContent::Msg_InitializeFamily", "transferStart", "sending")
        c_te_send = get_mark(crows, "PContent::Msg_InitializeFamily", "transferEnd", "sending")
        c_te_recv = get_mark(crows, "PContent::Reply_InitializeFamily", "transferEnd", "receiving")
        c_ep_recv = get_mark(crows, "PContent::Reply_InitializeFamily", "endpoint", "receiving")
        p_te_recv = get_mark(prows, "PContent::Msg_InitializeFamily", "transferEnd", "receiving")
        p_ep_recv = get_mark(prows, "PContent::Msg_InitializeFamily", "endpoint", "receiving")
        p_ep_send = get_mark(prows, "PContent::Reply_InitializeFamily", "endpoint", "sending")
        p_ts_send = get_mark(prows, "PContent::Reply_InitializeFamily", "transferStart", "sending")
        p_te_send = get_mark(prows, "PContent::Reply_InitializeFamily", "transferEnd", "sending")

        T2 = p_te_recv["startTime"]
        T4 = p_ep_recv["startTime"]
        T8 = p_ep_send["startTime"]
        d24 = T4 - T2
        d48 = T8 - T4
        rec = {
            "seqno": q,
            "tx_index": EXPECTED_SEQNOS.index(q) + 1,
            "content": {
                "endpoint_sending": c_ep_send["startTime"],
                "transferStart_sending": c_ts_send["startTime"],
                "transferEnd_sending": c_te_send["startTime"],
                "transferEnd_receiving_reply": c_te_recv["startTime"],
                "endpoint_receiving_reply": c_ep_recv["startTime"],
            },
            "parent": {
                "T2_receiving_transferEnd": T2,
                "T4_receiving_endpoint": T4,
                "T8_sending_endpoint_reply": T8,
                "T2_to_T4_ms": fmt(d24),
                "T4_to_T8_ms": fmt(d48),
                "reply_transferStart": p_ts_send["startTime"],
                "reply_transferEnd": p_te_send["startTime"],
            },
        }
        if q in provisional:
            p = provisional[q]
            rec["provisional_check"] = {
                "T2_match": abs(p["T2"] - T2) < 0.00005,
                "T4_match": abs(p["T4"] - T4) < 0.00005,
                "d24_match": abs(p["d24"] - d24) < 0.00005,
                "provided": p,
            }
        result["per_seqno"].append(rec)

    # Sanity: content interval should equal content endpoint send -> endpoint receive reply.
    for rec in result["per_seqno"]:
        c = rec["content"]
        rec["content_endpoint_to_endpoint_ms"] = fmt(
            c["endpoint_receiving_reply"] - c["endpoint_sending"])

    OUT.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("wrote", OUT)
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
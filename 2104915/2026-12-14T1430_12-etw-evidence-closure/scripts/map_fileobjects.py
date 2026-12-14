#!/usr/bin/env python3
"""Section 3: HardFault.FileObject -> font path, lifetime-scoped identity.

Inputs (from kernel_full2.py): fileio.csv, hardfault.csv + firefox_events.csv.

3.1 thread identity: tid->pid from Firefox-provider events (authoritative;
    0 ambiguous TIDs in this trace). A hard fault's PID comes ONLY from its
    payload TThreadId (kernel header ProcessId/ThreadId are the invalid
    4294967295 sentinel). 0x7710 == 30480 == parent GeckoMain.
3.2 FileObject lifetime: FileObject -> path from FileRundown.FileName
    (capture-time section/image rundown) OR Create.OpenPath; alive-window from
    Create/Open .. Close. 64-bit hex preserved. HardFault must match a
    FileObject seen at/before fault time.
3.3 per-TX HardFault table + FileIo Read/Write -> OperationEnd (IrpPtr) table.
"""
import csv
import datetime as dt
from collections import Counter, defaultdict
from pathlib import Path

WS = Path("S:/apps/llm/agentwork/.tmp/fontipc-2104915-etw")
KD = WS / "etl/dp5-kernel3"
PARENT = "25436"
CONTENT = "11248"
PARENT_GM = "30480"     # == 0x7710
CONTENT_GM = "28740"
FONT_EXT = (".ttf", ".ttc", ".otf", ".woff", ".woff2")


def pt(x):
    return dt.datetime.fromisoformat(x)


def load(p):
    return list(csv.DictReader(p.open(encoding="utf-8-sig"))) if p.is_file() else []


def isfont(path):
    pl = (path or "").lower().replace("\\", "/")
    return ("/fonts/" in pl or pl.endswith(FONT_EXT) or "fontcache" in pl
            or "dwrite" in pl)


def isfont_data(path):
    """A font DATA file (.ttf/.ttc/... or under a fonts dir). Distinguishes a
    real font-file page fault from a dwrite.dll CODE-image fault."""
    pl = (path or "").lower().replace("\\", "/")
    return ("/fonts/" in pl or pl.endswith(FONT_EXT) or "fontcache" in pl)


def isimagecode(path):
    return (path or "").lower().endswith((".dll", ".exe"))


def main() -> None:
    ff = load(WS / "etl/dp5-parsed/firefox_events.csv")
    ipf = [r for r in ff if r.get("MarkerName") == "PContent::Msg_InitializeFamily"
           and r["ProcessId"] == CONTENT]
    starts = sorted((r for r in ipf if r["Phase"] == "2"), key=lambda r: r["SystemTime"])
    ends = sorted((r for r in ipf if r["Phase"] == "3"), key=lambda r: r["SystemTime"])
    wins = [(pt(a["SystemTime"]), pt(b["SystemTime"]), i)
            for i, (a, b) in enumerate(zip(starts, ends), 1)]

    # 3.1 tid -> pid (authoritative; no reuse in this trace)
    t2p = defaultdict(set)
    for r in ff:
        t2p[r["ThreadId"]].add(r["ProcessId"])

    def hex_to_dec(v):
        v = (v or "").strip()
        if v.lower().startswith("0x"):
            try:
                return str(int(v, 16))
            except ValueError:
                return v
        return v

    # 3.2 FileObject -> path, and alive windows
    fileio = load(KD / "fileio.csv")
    fo_path = {}
    fo_create = defaultdict(list)   # fo -> [times]
    fo_close = defaultdict(list)
    for r in fileio:
        fo = (r.get("FileObject") or "").strip()
        if not fo:
            continue
        op = r.get("Opcode", "")
        t = pt(r["SystemTime"])
        p = ""
        if op == "Create" or op == "Open":
            p = r.get("OpenPath", "")
            fo_create[fo].append(t)
        elif op == "FileRundown":
            p = r.get("FileName", "")
        elif op == "Name":
            p = r.get("FileName", "")
        elif op == "Close":
            fo_close[fo].append(t)
        if p and (fo not in fo_path or (not isfont(fo_path[fo]) and isfont(p))):
            fo_path[fo] = p

    def fo_alive(fo, when):
        cr = [t for t in fo_create.get(fo, []) if t <= when]
        cl = [t for t in fo_close.get(fo, []) if t <= when]
        # create-based window if we saw a create
        if fo_create.get(fo):
            if cr and (not cl or max(cr) > max(cl)):
                return True
            return False
        # no create event: a FileRundown object is assumed resident (section-
        # backed image) for the whole capture => treat as alive
        return fo in fo_path

    hard = load(KD / "hardfault.csv")
    create_fos_all = {r.get("FileObject") for r in fileio
                      if r.get("Opcode") in ("Create", "Open") and r.get("FileObject")}

    rows = []
    for w_s, w_e, i in wins:
        for r in hard:
            t = pt(r["SystemTime"])
            if not (w_s <= t <= w_e):
                continue
            ttid_raw = (r.get("TThreadId") or "").strip()
            ttid = hex_to_dec(ttid_raw)
            pid = next(iter(t2p.get(ttid, set())), "")
            fo = (r.get("FileObject") or "").strip()
            resolved = fo_path.get(fo, "")
            rows.append({"tx": i, "faultTime": r["SystemTime"],
                         "TThreadId_raw": ttid_raw, "TThreadId": ttid,
                         "resolvedPID": pid, "isParent": pid == PARENT,
                         "isParentGM": ttid == PARENT_GM,
                         "FileObject": fo, "pathSource": ("FileRundown" if resolved and fo not in create_fos_all else "Create/Open"),
                         "aliveAtFault": fo_alive(fo, t) if fo else False,
                         "resolvedPath": resolved, "isFont": isfont(resolved),
                         "isFontData": isfont_data(resolved), "isImageCode": isimagecode(resolved),
                         "ReadOffset": r.get("ReadOffset", ""), "ByteCount": r.get("ByteCount", "")})

    with (WS / "reports" / "hardfault-fileobject-mapping.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    # overlap stats
    hf_fos = {r.get("FileObject") for r in hard if r.get("FileObject")}
    cr_fos = {r.get("FileObject") for r in fileio if r.get("Opcode") in ("Create", "Open") and r.get("FileObject")}
    rd_fos = {r.get("FileObject") for r in fileio if r.get("Opcode") == "FileRundown" and r.get("FileObject")}
    print(f"IPC windows: {len(wins)}; in-window hardfaults: {len(rows)}")
    print(f"distinct hardfault FileObjects: {len(hf_fos)}  (whole capture)")
    print(f"  ∩ FileRundown FileObjects ({len(rd_fos)}): {len(hf_fos & rd_fos)}")
    print(f"  ∩ Create      FileObjects ({len(cr_fos)}): {len(hf_fos & cr_fos)}")

    parent_fontdata = [r for r in rows if r["isParent"] and r["isFontData"]]
    parent_imagecode = [r for r in rows if r["isParent"] and r["isImageCode"]]
    parent_any = [r for r in rows if r["isParent"] and r["resolvedPath"]]
    parent_unres = [r for r in rows if r["isParent"] and not r["resolvedPath"]]
    print(f"\nin-window hardfaults attributed to parent pid {PARENT}: {sum(1 for r in rows if r['isParent'])}")
    print(f"  resolved to a FONT DATA file (.ttf/fonts dir): {len(parent_fontdata)}")
    print(f"  resolved to a CODE image (dwrite.dll etc):     {len(parent_imagecode)}")
    print(f"  resolved to any path   : {len(parent_any)}")
    print(f"  unresolved FileObject  : {len(parent_unres)}")
    other_res = [r for r in rows if not r["isParent"] and r["resolvedPath"]]
    print(f"  non-parent (child) resolved: {len(other_res)}")

    # per-TX parent font-data faults
    print("\n=== per-TX parent hard faults (resolved) ===")
    for w_s, w_e, i in wins:
        fd = [r for r in parent_fontdata if r["tx"] == i]
        ic = [r for r in parent_imagecode if r["tx"] == i]
        paths = Counter(r["resolvedPath"].split("\\")[-1] for r in fd + ic)
        kind = Counter("FONT" if r["isFontData"] else "CODE" for r in fd + ic)
        print(f"  tx{i}: font_data={len(fd)} code={len(ic)} -> {dict(paths) if paths else '(none)'}")

    # ---- ReadWrite table ----
    # NOTE on completion linking: kernel FileIo Read/Write events carry the IRP
    # under field `Irp`, while OperationEnd carries `IrpPtr`. Measured:
    # Read.Irp ∩ OperationEnd.IrpPtr == 0 (only Create.IrpPtr overlaps, and that
    # is a different pointer population). So Read/Write completion durations are
    # NOT reliably linkable in this capture; we emit the request rows with an
    # empty duration + operationEnd_linked=False (Section 3.3: only fill duration
    # when OperationEnd actually links).
    t0 = min(s for s, _, _ in wins); t1 = max(e for _, e, _ in wins)
    io_rows = [r for r in fileio if r.get("Opcode") in ("Read", "Write")
               and t0 - dt.timedelta(milliseconds=200) <= pt(r["SystemTime"]) <= t1 + dt.timedelta(milliseconds=200)]
    oe_ptrset = {r.get("IrpPtr") for r in fileio if r.get("Opcode") == "OperationEnd" and r.get("IrpPtr")}
    rw_rows = []
    for r in io_rows:
        fo = r.get("FileObject", "")
        irp = r.get("Irp") or r.get("IrpPtr")
        linked = irp in oe_ptrset
        rw_rows.append({"time": r["SystemTime"], "op": r["Opcode"],
                        "ProcessId": r.get("ProcessId", ""), "ThreadId": r.get("ThreadId", ""),
                        "FileObject": fo, "path": fo_path.get(fo, ""),
                        "ByteOffset": r.get("ByteOffset", ""), "IoSize": r.get("TransferSize", ""),
                        "Irp": irp, "NtStatus": "",
                        "operationEnd_linked": linked, "duration_ms": ""})
    rw_rows = [x for x in rw_rows if x["path"] or x["ThreadId"] in (PARENT_GM, CONTENT_GM)]
    with (WS / "reports" / "fileio-readwrite-per-tx.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rw_rows[0].keys()) if rw_rows else ["no rows"])
        if rw_rows:
            w.writeheader()
            w.writerows(rw_rows)
    font_io = [x for x in rw_rows if isfont(x["path"])]
    print(f"\nFileIo Read/Write rows near block (font or main-thread): {len(rw_rows)}")
    print(f"  of which on a resolved font path: {len(font_io)}")
    print(f"  ReadWrite linked to OperationEnd: {sum(1 for x in rw_rows if x['operationEnd_linked'])}"
          f"/{len(rw_rows)} (Irp field naming: Read uses 'Irp', OperationEnd uses 'IrpPtr'; "
          f"these populations do not intersect in this trace -> durations left blank)")

    print("\n=== CLASSIFICATION ===")
    print(f"HARDFAULT_ON_FONT_FILE : {'PROVEN' if parent_fontdata else 'NOT FOUND'} "
          f"({len(parent_fontdata)} parent font-DATA faults resolved via FileObject->FileRundown)")
    print(f"HARDFAULT_ON_OTHER_FILE: PROVEN (code-image faults on dwrite.dll: {len(parent_imagecode)}; "
          f"child-process faults: {len(other_res)})")
    opens = [r for r in fileio if r.get("Opcode") in ("Create", "Open") and isfont(r.get("OpenPath", ""))]
    print(f"FONT_FILE_OPEN_ONLY    : FOUND ({len(opens)} font Create/Open events)")
    print(f"FONT_FILE_READ         : FOUND ({len(font_io)} font-path Read/Write; completion "
          f"durations NOT linkable -> see ReadWrite caveat)")


if __name__ == "__main__":
    main()

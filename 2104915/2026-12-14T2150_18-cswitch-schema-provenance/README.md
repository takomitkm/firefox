# 2026-12-14T2150_18-cswitch-schema-provenance

fontipc-2104915-etw: targeted correction of the CSwitch audit — terminology,
authoritative schema/WaitReason names, byte-13 anomaly, and capture provenance.

## Corrections (see `reports/LOADCMAPS-CSWITCH-SCHEMA-AND-PROVENANCE-RECONCILIATION.md`)

- `{3d6fa8d1-...}` is the **Thread event class GUID**, NOT a provider GUID
  (classic NT Kernel Logger has no manifest Provider element in tracerpt).
- Microsoft + PerfView `CSwitchTraceData` offsets applied verbatim; v5 28-byte
  payload is schema-valid (>=24B) with 4 extra bytes unexplored.
- Official WaitReason names used (5=Suspended, 27=WrResource, 31=WrDispatchInt,
  32=WrPreempted, 37=MaximumWaitReason sentinel) — previous shifted names fixed.
- Byte-13 (OldThreadWaitMode) holds state-correlated values 44/100/101 (0/8810
  in {0,1}) -> WaitMode decoding NOT VERIFIED; offsets NOT moved.
- **CRITICAL provenance**: the per-TX CSwitch counts are PILOT5 ONLY (parent 25436,
  ETL dp5/trace.csv). They are NOT GHA cold (parent 8580, TX3 197ms / TX6 24.7ms);
  no CSwitch ETL exists for GHA. Cross-capture attribution retracted.
- A-F evidence levels: A/B/C supported (with caveats), D/E/F NOT DONE/NOT VERIFIED.
- Final: pilot5 usable with caveats; matched cold ETL needed for GHA leaf;
  stock ETW settles OS leaf, v3 only for family identity.

`reports-corrected/` holds the superseded audit + gates JSON + four earlier
reports with correction banners applied (current evidence state; originals live
in sessions 11-17). `analysis/cswitch-pilot5-corrected.json` is the canonical
pilot5 per-TX histogram (earlier cswitch-*.json are superseded intermediates).

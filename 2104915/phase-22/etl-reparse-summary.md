# ETL reparse summary (phase 22)

- v1 (diagnostic-next) used `from_address(LogfileHeader) - 8` to compensate for a ctypes layout error.
- v2 uses Windows-SDK structures verbatim (`ETW_BUFFER_CONTEXT` 4B; `EVENT_TRACE` 88B;
  `EVENT_TRACE_LOGFILEW.LogfileHeader` at offset 120), no manual address arithmetic.
- v1 covered 3 ETLs; v2 covers all 7.

| ETL | v1→v2 header fields | sha256 (v2) | clock | lost ev/buf |
|---|---|---|---|---|
| ffipc-b1-preflight2.etl | all match | b5dadd4728a7 | QPC | 0/0 |
| ffipc-b1-warm-r1.etl | all match | ec8521ee56a9 | QPC | 0/0 |
| ffipc-b1-warm-r2.etl | all match | f3c74b5ccaff | QPC | 0/0 |

All 7 ETLs: ReservedFlags=1 (QPC), PerfFreq=10,000,000, timestamp_scale=1.0,
TimeZone.Bias=-480 (UTC+08:00), EventsLost=0, BuffersLost=0, EndTime>StartTime.
No field disagreement between v1 and v2 on the 3 shared ETLs — the v1 offset hack
produced the same numeric header values, but v2 removes the unsupported manual compensation.

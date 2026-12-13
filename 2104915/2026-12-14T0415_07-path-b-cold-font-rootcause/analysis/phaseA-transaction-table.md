# Phase A — Per-transaction parent correlation (GHA cold_live_1)

Source: `profile-cold_live_1.json` (GHA run 49125630223), 1 ms profiler interval.
IPC intervals decoded from SplitStackMarker phase-2 (start) and phase-3 (end) rows.

| IPC | Start (ms) | End (ms) | Duration (ms) | Parent GeckoMain samples | GeckoMain CPU (ms) | Parent worker samples | InitializeFamily hits | ReadCMAP hits | Other font hits | CPU delta (ms) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 154.8063 | 161.5139 | 6.7076 | 7 | 6.223 | 0 | 0 | 0 | 0 | 6.223 |
| 2 | 429.9028 | 430.2758 | 0.3730 | 0 | 0.000 | 0 | 0 | 0 | 0 | 0.000 |
| 3 | 470.0783 | 667.4346 | 197.3563 | 194 | 173.775 | 611 | 0 | 0 | 0 | 173.775 |
| 4 | 718.4784 | 782.6493 | 64.1709 | 62 | 43.928 | 248 | 0 | 0 | 0 | 43.928 |
| 5 | 782.6621 | 782.8723 | 0.2102 | 0 | 0.000 | 0 | 0 | 0 | 0 | 0.000 |
| 6 | 782.8742 | 808.1012 | 25.2270 | 20 | 20.993 | 80 | 0 | 0 | 0 | 20.993 |

## Detailed GeckoMain categories inside each transaction

| IPC | Categories (sample counts) | Font samples inside |
|---:|---|---:|
| 1 | js_parse_or_jit=7 | 0 |
| 2 |  | 0 |
| 3 | js_parse_or_jit=153, other=18, zip_or_glob=10, browser_startup_other=7, unknown_or_wait=6 | 0 |
| 4 | js_parse_or_jit=55, other=4, browser_startup_other=2, zip_or_glob=1 | 0 |
| 5 |  | 0 |
| 6 | js_parse_or_jit=11, other=6, browser_startup_other=3 | 0 |

## Notes

- 1 ms sample interval; tx2 (0.373 ms) and tx5 (0.210 ms) are shorter than one sample period and cannot be resolved.
- Zero font-related samples inside any transaction (verified twice with expanded symbol cache).
- All 358 ReadCMAP samples occur at 1531–1898 ms, 723–1090 ms after tx6 ends at 808.101 ms.
- Parent CPU density during tx3 = 173.775 ms / 194 samples = 0.896 ms/sample (near 100% busy), but the work is JS parsing/compilation, not font initialization.

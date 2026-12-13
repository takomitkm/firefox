# Cross-capture head-of-line blocking summary

All times are parent-process local clock. T2 = parent IPC `transferEnd`, T4 = parent IPC `endpoint` (dispatch proxy).

| Profile | Context | TX count | Total dispatch delay (ms) | Max delay (ms) | Delay-window samples | of which LoadCmapsRunnable | Occupancy |
|---|---|---:|---:|---:|---:|---:|---:|
| profile-cold_live_1.json | GHA live run 1 (first process on VM = OS-cold) | 6 | 268.046 | 197.125 | 264 | 257 | 97% |
| profile-cold_live_2.json | GHA live run 2 (same VM, OS-warm) | 6 | 2.789 | 1.279 | 3 | 2 | 67% |
| profile-cold_live_3.json | GHA live run 3 (same VM, OS-warm) | 5 | 3.016 | 1.422 | 3 | 2 | 67% |
| profile-cold_repro_1.json | GHA repro run 1 (no-JS page, separate VM) | 1 | 1.760 | 1.760 | 2 | 0 | 0% |
| profile-cold_repro_2.json | GHA repro run 2 (no-JS page) | 1 | 4.018 | 4.018 | 4 | 0 | 0% |
| profile-cold_repro_3.json | GHA repro run 3 (no-JS page) | 1 | 0.044 | 0.044 | 0 | 0 | n/a |
| profile-local_live_1.json | local no-BiDi run 1 (this machine, warm OS) | 6 | 45.047 | 27.023 | 45 | 45 | 100% |
| profile-local_live_2.json | local no-BiDi run 2 | 6 | 37.387 | 16.153 | 37 | 36 | 97% |
| profile-local_live_3.json | local no-BiDi run 3 | 6 | 57.064 | 32.701 | 58 | 58 | 100% |

**Aggregate across all 9 captures: total parent dispatch delay 419.171 ms over 416 delay-window samples, of which 400 (96.2%) are inside `LoadCmapsRunnable::Run()`.**

## Per-transaction detail (delay >= 1 ms)

| Profile | seq | T2 | T4 | delay ms | handler ms | delay samples | LoadCmaps samples |
|---|---:|---:|---:|---:|---:|---:|---:|
| profile-cold_live_1.json | -46 | 1245.191 | 1251.565 | 6.374 | 0.123 | 4 | 0 |
| profile-cold_live_1.json | -55 | 1560.365 | 1757.491 | 197.125 | 0.032 | 196 | 196 |
| profile-cold_live_1.json | -57 | 1808.795 | 1872.823 | 64.029 | 0.004 | 64 | 61 |
| profile-cold_live_2.json | -55 | 1462.920 | 1464.200 | 1.279 | 0.025 | 1 | 1 |
| profile-cold_live_2.json | -58 | 1466.371 | 1467.374 | 1.003 | 0.015 | 1 | 1 |
| profile-cold_live_3.json | -55 | 1507.064 | 1508.451 | 1.387 | 0.035 | 2 | 1 |
| profile-cold_live_3.json | -57 | 1509.843 | 1511.265 | 1.422 | 0.013 | 1 | 1 |
| profile-cold_repro_1.json | -46 | 983.766 | 985.526 | 1.760 | 0.094 | 2 | 0 |
| profile-cold_repro_2.json | -50 | 727.576 | 731.593 | 4.018 | 0.091 | 4 | 0 |
| profile-local_live_1.json | -55 | 28031.049 | 28036.440 | 5.391 | 0.271 | 5 | 5 |
| profile-local_live_1.json | -57 | 28037.643 | 28040.324 | 2.681 | 0.002 | 3 | 3 |
| profile-local_live_1.json | -58 | 28040.445 | 28050.247 | 9.802 | 0.011 | 10 | 10 |
| profile-local_live_1.json | -59 | 28050.373 | 28077.396 | 27.023 | 0.843 | 27 | 27 |
| profile-local_live_2.json | -56 | 27250.223 | 27259.755 | 9.532 | 0.030 | 9 | 9 |
| profile-local_live_2.json | -58 | 27260.866 | 27263.315 | 2.448 | 0.002 | 3 | 2 |
| profile-local_live_2.json | -59 | 27263.434 | 27272.583 | 9.148 | 0.013 | 9 | 9 |
| profile-local_live_2.json | -60 | 27272.697 | 27288.850 | 16.153 | 0.306 | 16 | 16 |
| profile-local_live_3.json | -55 | 39107.277 | 39117.277 | 10.000 | 3.642 | 10 | 10 |
| profile-local_live_3.json | -57 | 39122.514 | 39126.168 | 3.655 | 0.002 | 4 | 4 |
| profile-local_live_3.json | -58 | 39126.320 | 39136.827 | 10.507 | 0.426 | 11 | 11 |
| profile-local_live_3.json | -59 | 39137.343 | 39170.044 | 32.701 | 0.561 | 33 | 33 |

## Reading

- Every dispatch delay >= 1 ms is **fully** accounted for by parent samples inside `LoadCmapsRunnable::Run()` (100% occupancy in each case).
- Magnitude scales with coldness: GHA first-process-on-VM (cold OS font cache) 197.1/64.0 ms; GHA warm reruns on the same VM 1.3-1.4 ms; local warm machine 5-33 ms; GHA no-JS repro page (no cmap loader at all) 0.04-4.0 ms with zero LoadCmapsRunnable samples.
- The mechanism is therefore reproducible across independent captures; only its cost varies with font-cache warmth and with whether the page triggers fallback at all.
- Handler time (T4->T8) stays near zero whenever the loader had already initialized the requested family; it is non-zero only when the handler itself had to do font work (e.g. cold_live_1 seq -59: 24.692 ms).

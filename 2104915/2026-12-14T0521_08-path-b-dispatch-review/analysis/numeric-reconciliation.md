# Numeric reconciliation

## 1. Parent CPU delta: 244.919 ms vs 238.7 ms

Source: `threadCPUDelta` on parent GeckoMain samples, plus parent IPC marker windows. Script: `scripts/p3_reconcile.py`; raw output `analysis/p3-numeric-reconciliation.json`.

Recalculated from the old (unaligned, content-clock) windows used in the prior report:

| TX | Samples | CPU delta |
|---:|---:|---:|
| 1 | 7 | 6.223 ms |
| 2 | 0 | 0.000 ms |
| 3 | 194 | 173.775 ms |
| 4 | 62 | 43.928 ms |
| 5 | 0 | 0.000 ms |
| 6 | 20 | 20.993 ms |
| **Sum** | 283 | **244.920 ms** (rounding: 244.919 ms in prompt) |

`244.920 − 6.223 = 238.696 ms` ≈ the `238.7 ms` quoted in the prior report's executive summary. **The 238.7 ms figure excluded TX1**; it was not derived from a different accumulation method. The intervals are non-overlapping (sorted IPC pairs) and boundary inclusive; per-sample `threadCPUDelta` values were summed. TX4 has 8 samples with zero/missing CPU delta, but the positive deltas still sum to 43.928 ms.

Using the corrected parent-local windows (authoritative):

| TX | Dispatch T2→T4 CPU | Handler T4→T8 CPU |
|---:|---:|---:|
| 1 | 5.819 ms | 0 |
| 2 | 0 | 0 |
| 3 | 15.309 ms | 0 |
| 4 | 7.310 ms | 0 |
| 5 | 0 | 0 |
| 6 | 0 | 2.606 ms |
| **Sum** | **28.438 ms** | **2.606 ms** |

The large wall-time waits have **low CPU** because the occupying `LoadCmapsRunnable`/DirectWrite task was mostly blocked/waiting. The old 244.9 ms CPU was computed from wrong process-local windows and must not be used as IPC CPU attribution.

## 2. ReadCMAP: 358 vs 60

Recalculated by walking every parent GeckoMain sample stack with the fully symbolized cache (1800+ addresses):

| Measure | Count |
|---|---:|
| Unique parent GeckoMain samples whose stack contains `gfxDWriteFontEntry::ReadCMAP` | **358** |
| Frame occurrences of `gfxDWriteFontEntry::ReadCMAP` across those stacks (a stack can contain two frames due to inlining/chained call) | 716 |
| Samples containing both `ReadCMAP` and `CreateFontFace` | 298 |
| Samples containing `CreateFontFace` | 319 |
| Samples whose **first** font-related leaf is `CreateFontFace` | 319 |
| Samples whose first font-related leaf is not `CreateFontFace` (the "60" in the prior table) | 60 |
| Time range of the 358 ReadCMAP-containing samples (parent clock) | 1531.1595–1897.6832 ms |

Conclusion: both numbers were describing different measures. The correct count of unique samples containing the exact `gfxDWriteFontEntry::ReadCMAP` frame is **358**. The "60" was the count of samples where `ReadCMAP` was not the leading font frame (e.g., `CopyFontTable` / `CreateFontFace` leaf). No other process/thread contributed to the 358; all were parent GeckoMain.

# Bug 2104915 — Corrected Root Cause (12-13 evening, symbolized profile evidence)

**THIS SUPERSEDES the earlier ROOT-CAUSE-REPORT.md conclusion.** The earlier report lacked native
symbols and misread the 929ms as a wait with no layout. With Mozilla's symbolication API v5
(`https://symbolication.services.mozilla.com/symbolicate/v5`, via proxy 127.0.0.1:7897) we resolved
the native frames, revealing the actual call path.

## Corrected finding

The 929ms "DoFlushPendingNotifications" in r1 is a **real, CPU-tiny but wall-clock-huge wait inside
table text layout**, caused by **font family initialization IPC** — NOT by frame construction and
NOT by the table-wrapper guard:

Symbolized leaf chain (923/930 samples in 5910–6840ms):
```
nsTableWrapperFrame::Reflow → nsTableFrame::Reflow → nsTableRowFrame::Reflow → nsTableCellFrame::Reflow
 → nsBlockFrame::Reflow → nsLineLayout::ReflowFrame → nsTextFrame::ReflowText
 → BuildTextRunsScanner::BuildTextRunForFrames → gfxFontGroup::MakeTextRun
 → gfxFontGroup::FindFontForChar → gfxPlatformFontList::InitializeFamily
 → PContent::Msg_InitializeFamily → IProtocol::ChannelSend
 → ZwWaitForAlertByThreadId (ntdll wait)
```

Counts in 930 samples:
- `nsTableWrapperFrame::Reflow`: 929
- `BuildTextRunsScanner`: 926
- `gfxPlatformFontList::InitializeFamily` / `PContent::Msg_InitializeFamily` / `ChannelSend`: 923
- CPU: only **6.6ms of 929ms** (930 samples, 9 with nonzero `threadCPUDelta`) — the rest is blocked
  in synchronous IPC to the browser process for font initialization.

## Decisive no-probe experiment (shot_run.py, headless screenshot, no geometry probe)

- Original live page (part 0 visible): content-process **Reflow 377ms**, Styles 180ms.
- All parts pushed off-screen (top spacer): content-process **Reflow 7.8ms**, Styles 194ms.

**Reflow drops 98% when nothing is visible; Styles is unchanged.** This proves:
1. `content-visibility` skip works correctly — off-screen tables are NOT laid out.
2. The reported "uninterrupted layout" is the **first-viewport table being laid out** (40 rows of
   complex content), where text layout triggers synchronous font-family initialization IPC.
3. Frame construction/style cost (82k descendants) is independent of visibility and is a separate,
   steady cost.

## Data correction table

| Claim (earlier report) | Corrected |
|---|---|
| "929ms reflow of visible part 0 + bookkeeping" | ✓ partially right, but the 929ms is *font IPC wait inside that reflow*, not layout computation |
| "frame construction dominates; reflow minor (264ms)" | Frame construction/style is a separate steady cost; on the *critical path to FCP*, reflow of the visible table (377ms, up to 929ms cold) is the blocking cost |
| "no native symbols" | Mozilla symbolication API v5 works via proxy; 927–930 symbols resolved |

## Files
- Symbolization: `symbolicate_profile.py`, `symbols/*.json`
- Clean no-probe profiles: `bench-results/profile-cleanbase.json`, `profile-nofirst.json`, `profile-cleanvis.json`
- Benchmark matrix: `bench_matrix.py`, `bench-results/matrix-*.json` (in progress)

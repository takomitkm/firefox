# Root-cause evidence matrix (phase 22)

Scope: historical data re-audited with corrected ETW ABI (§1) and QPC-native
join (phase 21). No new captures were run this round; experiment matrix A1–A5 /
B1–B3 is prepared but PENDING AUTHORIZATION for GHA dispatch (see
`capture-matrix.csv` / `capture-environment.json`).

| hypothesis | sub-claim | grade | evidence | caveat |
|---|---|---|---|---|
| A: Parent GeckoMain HOL by LoadCmapsRunnable | session-09 profiler: 96.2% of delay samples inside LoadCmapsRunnable on parent | SUPPORTED | session-09 GHA-cold profiler (different capture from this round) | no compiled instrumentation; runnable boundaries/family identity NOT VERIFIED |
| A | B1 warm dispatch gaps contain many parent-GM CSwitch OUT (47/55/62) | OBSERVED | `ipc-timeline-all.csv`, QPC join, ±0.1888ms stable | warm only; CSwitch ≠ proof of LoadCmapsRunnable identity; off-CPU median 0.37–0.55ms over full captures |
| A | run-to-completion (`break` + repost Idle) mechanism | SUPPORTED | FF162 source pin `935724ec422`, `gfxPlatformFontList.cpp:1596-1721` | static source reading, not observed per-request this round |
| A | **direct mechanism for GHA TX3/TX4 197/64ms** | NOT VERIFIED | no GHA-cold ETL; no instrumentation; TX3/TX4 family identity unknown | do not upgrade SUPPORTED→PROVEN without matched capture |
| B: DirectWrite / font file I/O cold cost | hardfault-file correlation for B1 warm parent TIDs | PARTIAL / NOT VERIFIED for font attribution | `hardfault-file-correlation.csv` (FileObject preserved); FileRundown paths unresolved for most | no font path resolved → cannot count "font HardFault"; no GHA-cold ETL |
| B | cmap read cost inside handler | SUPPORTED (historical) | Bug 2052450 comment: parent enumerates DirectWrite faces + reads cmap (file I/O) | external bug report, not independently reproduced this round |
| B | **cold OS cache extra delay** | NOT VERIFIED | cold axis NOT RUN in all local/B1 work; GHA runner cold candidate unverified | fresh Firefox profile ≠ OS font cache cold |
| C: BiDi harness interference | original r1 parent has 738 BiDi samples + 184 Places samples, 924 total in 922.91ms window | OBSERVED | Bugzilla Comment 6 + session-05/06 | sample counts ≠ duration; parent CPU delta ~6.83ms |
| C | no-BiDi runs show 12.7/13.3/25.2ms IPC (vs 922.91ms) | OBSERVED | Bugzilla Comment 6 B1/B2/B3 | warm OS cache; not strictly matched → cannot quantify contribution |
| C | polling causally explains X ms of 922.91ms | NOT VERIFIED | no matched cold × BiDi matrix run this round | requires A1–A5 with cold candidate runner |
| D: multiple factors stacked | plausible but not quantified | SUSPECTED | A (HOL) + B (cold font I/O) + C (harness) each partially supported | needs matched captures to attribute duration per factor |
| E: NOT REPRODUCED | not applicable yet | N/A | controlled cold matrix not run | do not declare historical result invalid |

## Decision rules applied
- No single sample or single capture promoted to root cause.
- `LoadCmapsRunnable` source-proven mechanics ≠ per-request identity without instrumentation.
- `WrLpcReply`/`WrResource` wait reasons not mapped to DirectWrite without independent evidence.
- pilot5 CSwitch stays pilot5; GHA-cold has no ETL; B1 ETLs stay warm.
- Cross-capture sample counts are not summed into one wall-clock timeline.

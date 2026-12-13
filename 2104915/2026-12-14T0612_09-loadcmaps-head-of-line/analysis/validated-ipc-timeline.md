# Validated IPC timeline — Bug 2104915 Path B (`PContent::Msg_InitializeFamily`, cold_live_1)

Status: independent re-decode from the raw profile, read-only with respect to original evidence.
No prior report was used as a data source; this file was produced only from the raw JSON and the
pinned-revision source. All numbers below were recomputed by the scripts listed in §0.

## 0. Evidence and method

- Raw profile: `S:/apps/llm/agentwork/artifacts/firefox-wall-diagnostic/bug-2104915/gha-results/49125630223/font-cold-live/profile-cold_live_1.json`
- SHA-256 of the raw profile (computed over all 21,134,851 bytes):
  `144ba5110418696dfcba63b614d9f7053725dfce6fba50a10e275b5961daadb3`
- Profile format version 36; `meta.configuration.features = ["js","seqstyle","stackwalk","ipcmessages","processcpu"]`,
  `interval = 1` ms, requested thread list `["GeckoMain","Compositor","Renderer","DOM Worker"]`.
- Scripts written for this validation (all new files, nothing modified):
  - `scripts/p2_profile_structure.py` → `analysis/profile-structure.json`
  - `scripts/p2_ipc_rows.py` → `analysis/ipc-markers-all.json` (15,596 IPC-family rows decoded)
  - `scripts/p3_tx_decode.py` → `analysis/validated-ipc-rows.json`
  - `scripts/p4_timeline_calc.py` → `analysis/validated-ipc-timeline.json`
  - each was checked with `S:/apps/llm/agentwork/scripts/py_precheck.py` (PASS) and `ruff check` (clean).
- Source semantics were verified at pinned revision `37cde210054934bf909a7b6bb83a4c3e51441d0f`
  (files fetched from `hg.mozilla.org/mozilla-central/raw-file/<REV>/...` where the archived corpus
  did not contain them; the archived `ipc/glue/MessageChannel.cpp` and `MessageChannel.h`
  hashes equal the pinned-revision downloads).

## 1. Process identity, `meta.startTime`, and why raw cross-process timestamps must not be compared

| role | location in profile | PID | TID (GeckoMain) | `meta.startTime` (ms) | `startTimeAsQueryPerformanceCounterValue` |
|---|---|---|---:|---:|---:|
| parent (browser) | top-level `threads[]`, top-level `meta` | **8580** | 8312 | **1797174454615.1326** | 1829790057 |
| content | `processes[6]`, `processes[6].meta` | **7960** | 7928 | **1797174455705.6165** | 1840692586 |

- Parent `meta.startTime` is the top-level `meta`; content is `processes[6].meta`
  (`processType = 2` = content; parent top-level `meta.processType = 0`).
- Difference of the two `meta.startTime` anchors:
  `1797174455705.6165 − 1797174454615.1326 = 1090.4839 ms` (`content_startTime_minus_parent_ms`).
- QueryPerformanceCounter snapshots differ by `1840692586 − 1829790057 = 10,902,529` ticks;
  at the usual 10 MHz QPC rate this equals **1090.2529 ms**, and the same-event IPC pairs
  (§2/§3) give **1090.2426–1090.2728 ms** (request send-complete → receive-complete, and
  reply send-complete → receive-complete). The wall-clock `meta.startTime` difference and the
  QPC/event-derived offset differ by ~0.23 ms (anchor-registration vs QPC-creation skew).

**Why raw cross-process timestamps must not be compared:** every thread's marker rows carry
timestamps relative to *that process's own* `meta.startTime` (the content process starts its own
timeline at 0; the parent likewise). A content row at `t = 470.0783` and a parent row at
`t = 1560.3652` are the *same* transaction once the ~1090.25 ms offset is applied; without the
offset, naive subtraction invents a ~1090 ms "delay" that does not exist. Additionally the
anchor itself is uncertain by ~0.2 ms (two different ways of estimating it disagree), so:
- durations must be computed **within** one process (all six intervals in §2 are content-only;
  all parent deltas in §4 are parent-only);
- cross-process ordering must be established through `messageSeqno`/`otherPid` correlation
  (§6), with the offset used only as a sanity bridge;
- cross-process microsecond-level comparisons are not supported by this evidence.

## 2. Content side — `PContent::Msg_InitializeFamily` SplitStackMarker pairs and exact intervals

The content `GeckoMain` (pid 7960) contains exactly 12 rows named
`PContent::Msg_InitializeFamily`, `data.type = "StackMarker"`, in six phase-2/phase-3 pairs
(`phase 2` = interval start with `startTime` set and `endTime = 0`; `phase 3` = interval end
with `endTime` set and `startTime = 0`). These are IPDL-generated `AUTO_PROFILER_MARKER`
(`ipc/ipdl/ipdl/lower.py`, `sendBlocking`, lines ~5160–5199) bracket markers around the whole
synchronous `ChannelSend(...)`; `AutoProfilerTracing` emits `IntervalStart` in its constructor
and `IntervalEnd` in its destructor (`tools/profiler/public/ProfilerMarkers.h:521–566` at REV).
They therefore span the full content-side synchronous round trip, not just the write.

Correlation to seqnos is exact via the content IPC endpoint markers (same thread, same
transaction window; the endpoint-sending marker sits a few microseconds after phase 2, the
reply endpoint-receiving marker a few microseconds before phase 3). Raw examples:

```json
// content GeckoMain, row 6957 (phase 2 start)
[4708, 154.8063, 0, 2, 16, {"type": "StackMarker"}]   // name string idx 4708 = "PContent::Msg_InitializeFamily"
// content GeckoMain, row 6968 (phase 3 end)
[4708, 0, 161.5139, 3, 16, {"type": "StackMarker"}]
```

| tx | seqno | phase-2 start (ms, content) | phase-3 end (ms, content) | exact duration (ms) | content IPC endpoint send | content reply endpoint recv |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | **-46** | 154.8063 | 161.5139 | **6.7076** | 154.8108 | 161.5124 |
| 2 | **-50** | 429.9028 | 430.2758 | **0.3730** | 429.9067 | 430.2743 |
| 3 | **-55** | 470.0783 | 667.4346 | **197.3563** | 470.0810 | 667.4312 |
| 4 | **-57** | 718.4784 | 782.6493 | **64.1709** | 718.4830 | 782.6473 |
| 5 | **-58** | 782.6621 | 782.8723 | **0.2102** | 782.6634 | 782.8714 |
| 6 | **-59** | 782.8742 | 808.1012 | **25.2270** | 782.8749 | 808.0992 |

Total of the six exact intervals: **294.0450 ms**. The seqnos present on the content IPC rows
are exactly `-46, -50, -55, -57, -58, -59` (the same six transactions). Negative seqnos are
expected: `MessageChannel::NextSeqno()` returns `(mSide == ChildSide) ? --mNextSeqno : ++mNextSeqno`
(`ipc/glue/MessageChannel.h:389–392`), so child-side messages are numbered −1, −2, ….

## 3. Parent side — IPC marker rows for each seqno

Parent GeckoMain (pid 8580, tid 8312) rows. All six transactions have the same five-row shape:
request **transferEnd / receiving / unknown**, request **endpoint / receiving / parent**,
reply **endpoint / sending / parent**, reply **transferStart / sending / unknown**, reply
**transferEnd / sending / unknown**. There is deliberately **no** parent request
`transferStart` row: the receiving channel code only emits `TransferEnd` after a complete
message is read (`ipc_channel_win.cc:378–379`), while `TransferStart` is emit-side only.

| seqno | Msg transferEnd (recv, unknown) | Msg endpoint (recv, parent) | Reply endpoint (send, parent) | Reply transferStart (send, unknown) | Reply transferEnd (send, unknown) |
|---:|---:|---:|---:|---:|---:|
| -46 | 1245.1907 | 1251.5652 | 1251.6882 | 1251.6917 | 1251.7393 |
| -50 | 1520.2309 | 1520.3371 | 1520.4241 | 1520.4279 | 1520.4861 |
| -55 | 1560.3652 | 1757.4905 | 1757.5226 | 1757.5272 | 1757.5735 |
| -57 | 1808.7946 | 1872.8233 | 1872.8277 | 1872.8300 | 1872.8621 |
| -58 | 1872.9877 | 1873.0087 | 1873.0392 | 1873.0421 | 1873.1014 |
| -59 | 1873.1802 | 1873.5709 | 1898.2626 | 1898.2702 | 1898.2944 |

Thread attribution (from the marker `threadId` payload field, not the containing thread):
- endpoint rows on both sides carry **no** `threadId` — they are emitted on the profiled worker
  thread (GeckoMain 8312 parent / 7928 content);
- transfer `transferEnd` rows carry `threadId = 2480` (parent) / `7716` (content) — emitted on the
  unprofiled channel I/O thread, placed on the main thread's marker track by the fallback in
  `ipc_channel_utils.cc:44–52`;
- `transferStart` rows usually carry no `threadId` (the first write can be issued inline on the
  calling GeckoMain thread), and in one content case carry `7716` (deferred to the I/O thread).

Raw parent example (seqno -55):

```json
// parent GeckoMain row 18186 — T2
[3761, 1560.3652, 0, 0, 16, {"type":"IPC","startTime":1560.3652,"endTime":1560.3652,
 "otherPid":7960,"messageSeqno":-55,"messageType":"PContent::Msg_InitializeFamily",
 "side":"unknown","direction":"receiving","phase":"transferEnd","sync":true,"threadId":2480}]
// parent row 18217 — T4
[3761, 1757.4905, 0, 0, 16, {"type":"IPC","startTime":1757.4905,"endTime":1757.4905,
 "otherPid":7960,"messageSeqno":-55,"messageType":"PContent::Msg_InitializeFamily",
 "side":"parent","direction":"receiving","phase":"endpoint","sync":true}]
// parent row 18218 — T8
[3761, 1757.5226, 0, 0, 16, {"type":"IPC","startTime":1757.5226,"endTime":1757.5226,
 "otherPid":7960,"messageSeqno":-55,"messageType":"PContent::Reply_InitializeFamily",
 "side":"parent","direction":"sending","phase":"endpoint","sync":true}]
```

## 4. Parent T2 / T4 / T8 and deltas, all six (recomputed)

Definitions (source-verified in §5):
- **T2** = parent `transferEnd`, direction `receiving`: the parent channel I/O layer finished
  reading the complete request message from the pipe.
- **T4** = parent `endpoint`, direction `receiving`: `DispatchMessage` emits this immediately
  before dispatch, i.e. on the worker thread at dequeue/dispatch start — a **dispatch-time proxy**,
  not the `RecvInitializeFamily` entry itself.
- **T8** = parent `endpoint`, direction `sending`, message `Reply_InitializeFamily`:
  `DispatchMessage` emits this immediately after `DispatchSyncMessage` (and therefore
  `OnMessageReceived` → `RecvInitializeFamily`) returns, before the reply is handed to the link —
  a handler-return proxy.

| seqno (tx) | T2 | T4 | T8 | **T2→T4** | **T4→T8** |
|---:|---:|---:|---:|---:|---:|
| -46 (tx1) | 1245.1907 | 1251.5652 | 1251.6882 | **6.3745** | **0.1230** |
| -50 (tx2) | 1520.2309 | 1520.3371 | 1520.4241 | **0.1062** | **0.0870** |
| -55 (tx3) | 1560.3652 | 1757.4905 | 1757.5226 | **197.1253** | **0.0321** |
| -57 (tx4) | 1808.7946 | 1872.8233 | 1872.8277 | **64.0287** | **0.0044** |
| -58 (tx5) | 1872.9877 | 1873.0087 | 1873.0392 | **0.0210** | **0.0305** |
| -59 (tx6) | 1873.1802 | 1873.5709 | 1898.2626 | **0.3907** | **24.6917** |

Provisional-value check (as supplied):
- tx3 = seqno **-55**: T2 `1560.3652` ✔, T4 `1757.4905` ✔, T2→T4 `197.1253` ✔ — **confirmed exactly**.
- tx4 = seqno **-57**: T2 `1808.7946` ✔, T4 `1872.8233` ✔, T2→T4 `64.0287` ✔ — **confirmed exactly**.

New/notable values beyond the provisional pair: tx6 (seqno -59) has **T4→T8 = 24.6917 ms** —
nearly the whole content-side 25.227 ms transaction is accounted for by the parent
dispatch→reply span. tx1 has a 6.37 ms T2→T4 queue delay; tx2/tx5 are sub-0.4 ms in both spans.
For tx3 and tx4 the large values are almost entirely **T2→T4 (queue/dispatch delay)**, not handler
execution (T4→T8 = 0.0321 / 0.0044 ms).

## 5. Pinned-revision source semantics (REV `37cde210054934bf909a7b6bb83a4c3e51441d0f`)

Files and hashes (downloaded at REV; the first two equal the archived corpus copies):

| file | SHA-256 |
|---|---|
| `ipc/glue/MessageChannel.cpp` | `ba6ab0ff1eac8128942bf47507a0c40985aa211c8481fd7542b908a95bc5464a` |
| `ipc/glue/MessageChannel.h` | `3b8bb1e4a0d057e17654fc4b71caca50be69175bd8bcaf888a42aba225cba5f4` |
| `ipc/chromium/src/chrome/common/ipc_channel_win.cc` | `eb60a1a08bdeede28af759f3e2aa9a61078486fc99041930d8f1a7e28f47451d` |
| `ipc/chromium/src/chrome/common/ipc_channel_utils.cc` | `94e73579cad189a9dac2692e1efdd8c42555707c47e8f2259a3f42b98370c918` |
| `tools/profiler/public/ProfilerMarkers.h` | `81411397df8e43589b8d79637937b456eb801d4a52c5d76e5748c457d5b4af1e` |

### 5.1 `IPCMarker` payload (`ipc/glue/MessageChannel.h:771–877`)

`PayloadFields` (string names as they appear in the raw JSON data dictionaries):
`startTime`, `endTime`, `otherPid`, `messageSeqno`, `messageType`, `side`, `direction`, `phase`,
`sync`, `threadId` (last one only when the marker is emitted from a non-profiled origin thread).
String mappings exactly as observed in the profile:
- side: `ParentSide → "parent"`, `ChildSide → "child"`, `UnknownSide → "unknown"`
  (`IPCSideToString`, line 836);
- direction: `eSending → "sending"`, `eReceiving → "receiving"` (line 851);
- phase: `Endpoint → "endpoint"`, `TransferStart → "transferStart"`, `TransferEnd → "transferEnd"`
  (line 864); enum at `MessageChannel.h:62–66`.

### 5.2 `MessageChannel::AddProfilerMarker` (`MessageChannel.cpp:2314–2360`)

- Emits `PROFILER_MARKER("IPC", IPC, ...)` with `IPCMarker, now, now, pid, aMessage.seqno(),
  aMessage.type(), mSide, aDirection, MessagePhase::Endpoint, aMessage.is_sync(), ...`
  (lines 2356–2357).
- **It always emits `MessagePhase::Endpoint`.** `mSide` is the channel's side
  (`parent` on the browser-side PContent channel, `child` on the content-side channel).
- Timestamp is `TimeStamp::Now()` at the call site. The thread is the current thread when it is
  being profiled for markers, otherwise the main thread with the real origin thread recorded in
  `threadId` (lines 2344–2359).
- Consequence: **endpoint rows are dispatch/send-call-site markers**, not transport-receive and
  not handler-entry markers.

### 5.3 `OnMessageReceivedFromLink` (`MessageChannel.cpp:992–1105`)

- Called from the channel link when a message arrives (on the I/O path); it handles special
  messages, sync replies (`HandleReply`), compression, and posts a `MessageTask` for the worker
  thread. It does **not** call `AddProfilerMarker` for the message, so there is no IPC marker at
  transport arrival other than the Windows-channel `transferEnd` (§5.6). The `IPCDispatch` flow
  marker in this function is only emitted when the `Flows` feature is active; that feature is not
  in this profile's configuration.

### 5.4 `DispatchMessage` (`MessageChannel.cpp:1685–1749`)

- Line 1706: `AddProfilerMarker(*aMsg, MessageDirection::eReceiving);` — emitted on the worker
  thread at the start of dispatch, immediately before `DispatchSyncMessage`.
- Line 1747: `AddProfilerMarker(*reply, MessageDirection::eSending);` — emitted after
  `DispatchSyncMessage` returns and before `SendMessageToLink(std::move(reply))`.
- `DispatchSyncMessage` (lines 1753–1778) calls `aProxy->Get()->OnMessageReceived(aMsg, aReply)`
  (line 1763) and then sets `aReply->set_seqno(aMsg.seqno())` (line 1774), which is why the reply
  markers carry the same `messageSeqno` as the request.
- **Therefore the receiving `endpoint` row is a dispatch-time proxy, not a direct
  `RecvInitializeFamily` entry marker.** Do not upgrade it without a handler-entry timestamp;
  none exists in this profile. `T4→T8` is the duration of `DispatchSyncMessage` (dispatch plumbing
  + `OnMessageReceived` → `RecvInitializeFamily` + reply construction), the best available
  parent-service-time proxy.

### 5.5 `Send` (sync) (`MessageChannel.cpp:1213–1413`)

- Line 1296: `aMsg->set_seqno(NextSeqno());`
- Line 1321: `AddProfilerMarker(*aMsg, MessageDirection::eSending);` — content-side sending
  endpoint, immediately before `SendMessageToLink`.
- Line 1411: after the sync wait loop completes, `AddProfilerMarker(*reply,
  MessageDirection::eReceiving);` — content-side reply-receiving endpoint at `Send()` return.
- The asynchronous `Send` overload (`MessageChannel.cpp:706–729`) likewise emits the sending
  endpoint at line 728. All endpoint rows are therefore call-site proxies at the API boundary.

### 5.6 Windows channel transport markers (`ipc_channel_win.cc`, `ipc_channel_utils.cc`)

- `AddIPCProfilerMarker` (`ipc_channel_utils.cc:13–53`) emits `IPCMarker` with
  `mozilla::ipc::UnknownSide`, the given `aDirection`/`aPhase`, `aMessage.seqno()`, and the same
  `threadId` fallback. This is why all `transferStart`/`transferEnd` rows have `side = "unknown"`.
- `ChannelWin::ProcessIncomingMessages` (`ipc_channel_win.cc:378–379`): after a complete message
  has been read from the pipe, emit `eReceiving` + `TransferEnd`. This is **T2**: bytes fully
  received on the parent I/O thread, before `listener_->OnMessageReceived(...)` (line ~399) and
  before any worker-thread dispatch.
- `ChannelWin::ProcessOutgoingMessages` (`ipc_channel_win.cc:435–436`): when the buffered write
  completes (`iter.Done()`), emit `eSending` + `TransferEnd`; at the start of the first write of a
  message (line 453–454) emit `eSending` + `TransferStart`. These are the reply `transferStart`
  and `transferEnd` rows on the parent.

**Semantic summary for Path B:**
T2 = transport read-complete on the I/O thread; T4 = dispatch-begin proxy on GeckoMain;
T8 = reply-send-call-site proxy immediately after handler return. T2→T4 is queueing + dispatch
delay (message waiting for the busy parent worker thread), T4→T8 is the parent worker-thread
service span. None of the three is a direct font-handler entry/exit timestamp.

## 6. Content TX → parent counterpart mapping via `messageSeqno`

| tx (chronological) | content split pair (start–end) | content seqno | parent counterpart rows |
|---:|---|---:|---|
| 1 | 154.8063–161.5139 | -46 | 1245.1907 / 1251.5652 / 1251.6882 |
| 2 | 429.9028–430.2758 | -50 | 1520.2309 / 1520.3371 / 1520.4241 |
| 3 | 470.0783–667.4346 | -55 | 1560.3652 / 1757.4905 / 1757.5226 |
| 4 | 718.4784–782.6493 | -57 | 1808.7946 / 1872.8233 / 1872.8277 |
| 5 | 782.6621–782.8723 | -58 | 1872.9877 / 1873.0087 / 1873.0392 |
| 6 | 782.8742–808.1012 | -59 | 1873.1802 / 1873.5709 / 1898.2626 |

`otherPid` cross-checks both directions: content IPC rows have `otherPid = 8580`; parent IPC rows
have `otherPid = 7960`. The content split markers themselves carry no seqno; the assignment above
is anchored by the content endpoint-sending row (`messageSeqno`) a few microseconds after each
phase-2 start, and confirmed by the reply endpoint-receiving row before each phase-3 end.

## 7. Conclusions from this independent decode

1. The six seqnos, PIDs (8580 parent / 7960 content), and the ~1090 ms offset are confirmed from
   raw data. The offset is ~1090.25 ms by QPC/event correlation, ~1090.48 ms by `meta.startTime`
   difference; both are consistent with "~1090 ms", with a ~0.2 ms anchor uncertainty.
2. The six content-side exact intervals are **6.7076 / 0.3730 / 197.3563 / 64.1709 / 0.2102 /
   25.2270 ms**, total **294.0450 ms**.
3. The supplied provisional parent values for tx3 and tx4 are **confirmed exactly**, including
   the T2→T4 deltas 197.1253 ms and 64.0287 ms.
4. The dominant cost of tx3 and tx4 is T2→T4 (transport-complete → dispatch start) on the parent,
   i.e. queueing behind a busy parent GeckoMain — not parent handler execution
   (T4→T8 = 0.0321 / 0.0044 ms).
5. tx6 is different: T4→T8 = **24.6917 ms**, i.e. almost the entire 25.227 ms content-side
   transaction is spent between parent dispatch start and the reply being handed off. This is a
   parent worker-thread service span, but this decode does not attribute it to specific functions;
   symbolization/stack attribution for that span is an explicit gap (see §8).
6. Source semantics are fixed: `transferEnd` (receiving) = transport read complete on the I/O
   thread; `endpoint` (receiving) = dispatch-time proxy on the worker thread; `endpoint` (sending
   reply) = handler-return/call-site proxy. The endpoint marker must not be relabeled as a direct
   `RecvInitializeFamily` entry marker.

## 8. Gaps / limitations

- No direct `RecvInitializeFamily` entry/exit timestamp exists in the profile format here; T4/T8
  are dispatch/call-site proxies bracketing `DispatchSyncMessage` on the same worker thread.
- The transfer markers carry `side = "unknown"` by construction (`AddIPCProfilerMarker` passes
  `UnknownSide`); "parent" vs "child" for transfer rows is established by process/`otherPid`
  context, not by the marker's side field.
- Cross-process alignment is only good to ~0.1–0.3 ms (anchor skew + pair jitter); no
  cross-process microsecond claims should be based on raw timestamps.
- The content split markers carry no `messageSeqno`; mapping relies on the adjacent endpoint rows.
- This decode did not independently symbolize the parent samples inside tx6's T4→T8 span; the
  duration is marker-derived and exact, but the functions executed there are not re-established
  in this file.
- Source line numbers are for REV `37cde210054934bf909a7b6bb83a4c3e51441d0f`; `MessageChannel.cpp`
  and `.h` were additionally verified byte-identical against the archived corpus copies.

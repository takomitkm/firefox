/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

// Diagnostic-only font initialisation tracing helpers (Bug 2104915).
//
// This header is part of a diagnostic patch, NOT production code. It adds
// Gecko Profiler markers with stable correlation ids so a profile can join:
//   loadTaskRunId     -> LoadCmapsRunnable::Run() invocation (parent process)
//   familyOperationId -> one family initialisation operation (per process)
//   requestId         -> one synchronous PContent::Msg_InitializeFamily request
//                        (allocated in the parent process)
//
// Cross-process / cross-channel correlation of the synchronous font-family
// initialisation IPC uses a COMPOUND key (diagnostic IPC id), NOT the raw
// MessageChannel sequence number alone. See gfxPlatformFontList.cpp /
// ipc/glue/MessageChannel.cpp for the rationale: MessageChannel::mNextSeqno is
// per-channel and per-side, so a bare seqno is unique only inside one
// (channel, side) pair and can collide across content processes. The compound
// key is (messageSeqno, channelHash), where channelHash is a 32-bit narrowing
// of the per-actor channel UUID and messageSeqno is preserved unchanged across
// the transport. See diagIpcId() below.
//
// Only profiler markers are emitted. Expensive value computation (String
// materialisation, shmem reads) happens inside the helpers, which short-circuit
// when the profiler is not collecting markers, so there is no hot-path work and
// no file writes when profiling is off.

#ifndef mozilla_FontInitDiagnostics_h
#define mozilla_FontInitDiagnostics_h

#include "GeckoProfiler.h"  // PROFILER_MARKER_FMT, categories, profiler_* ids
#include "mozilla/Attributes.h"
#include "mozilla/ProfilerUtils.h"

#include <atomic>
#include <cstdint>
#include <limits>

namespace mozilla {
namespace fontinitdiag {

// Thread-local diagnostic context. At most one of loadTaskRunId / requestId is
// non-zero in normal operation, so a join never confuses the background loader
// with a synchronous IPC handler.
struct Context final {
  uint64_t loadTaskRunId = 0;
  uint64_t requestId = 0;
  uint64_t familyOperationId = 0;
  uint32_t generation = 0;
  uint32_t familyIndex = std::numeric_limits<uint32_t>::max();
  uint32_t faceIndex = std::numeric_limits<uint32_t>::max();
  bool loadCmaps = false;
  bool loadCmapsTask = false;
  bool syncRequest = false;
};

// `inline` (C++17) gives a single thread_local entity across all translation
// units that include this header. Without it each TU would get its own copy.
inline thread_local Context* sContext = nullptr;

class MOZ_RAII AutoContext final {
 public:
  explicit AutoContext(Context& aContext) : mPrevious(sContext) {
    sContext = &aContext;
  }
  ~AutoContext() { sContext = mPrevious; }

  AutoContext(const AutoContext&) = delete;
  AutoContext& operator=(const AutoContext&) = delete;

 private:
  Context* mPrevious;
};

// Process-wide id allocation. Counters live in THIS namespace (external
// linkage) so every translation unit shares one sequence per process; they are
// deliberately NOT in an anonymous namespace, which would give each TU its own
// counter restarting from 1.
//
// Scoping (documented for the analysis side):
//   * loadTaskRunId, familyOperationId, requestId are unique per PROCESS only.
//   * requestId and the handler markers are parent-process only.
//   * familyOperationId is process-local: a child sync-send op and a parent
//     handler op get independent values, so familyOperationId is used for
//     per-process correlation only, never as a cross-process key.
// Cross-process joining relies on (generation, familyIndex, key) plus the
// compound IPC id (diagnostic seqno + channelHash), never on these counters.
extern std::atomic<uint64_t> sNextLoadTaskRunId;
extern std::atomic<uint64_t> sNextFamilyOperationId;
extern std::atomic<uint64_t> sNextSyncRequestId;

inline uint64_t NextId(std::atomic<uint64_t>& aCounter) {
  return aCounter.fetch_add(1, std::memory_order_relaxed) + 1;
}

inline uint64_t NextRequestId() { return NextId(sNextSyncRequestId); }
inline uint64_t NextFamilyOperationId() {
  return NextId(sNextFamilyOperationId);
}

// Current diagnostic context accessors.
inline uint64_t LoadTaskRunId() { return sContext ? sContext->loadTaskRunId : 0; }
inline uint64_t RequestId() { return sContext ? sContext->requestId : 0; }
inline uint64_t FamilyOperationId() {
  return sContext ? sContext->familyOperationId : 0;
}
inline bool InLoadCmapsTask() { return sContext && sContext->loadCmapsTask; }
inline bool InSyncRequest() { return sContext && sContext->syncRequest; }
inline uint32_t Generation() { return sContext ? sContext->generation : 0; }
inline uint32_t FamilyIndex() {
  return sContext ? sContext->familyIndex
                  : std::numeric_limits<uint32_t>::max();
}
inline bool LoadCmapsFlag() { return sContext && sContext->loadCmaps; }

inline uint32_t DiagPid() {
  return static_cast<uint32_t>(profiler_current_process_id().ToNumber());
}
inline uint32_t DiagTid() {
  return static_cast<uint32_t>(profiler_current_thread_id().ToNumber());
}

#define FONTINIT_DIAG_MARKER(fmt, ...) \
  PROFILER_MARKER_FMT("FontInit", GRAPHICS, {}, fmt, ##__VA_ARGS__)

// LoadCmapsRunnable lifecycle events. The string literal aEvent is captured by
// pointer and formatted only when markers are being collected. aIndex is the
// current family cursor (mStartIndex on enter/schedule, mIndex on exit paths).
inline void MarkerTaskEvent(const char* aEvent, uint64_t aRunId,
                            uint32_t aGeneration, uint32_t aIndex,
                            uint32_t aCursor, bool aLoadCmapsTask) {
  FONTINIT_DIAG_MARKER(
      "loadtask ev=%s run=%llu gen=%u idx=%u cur=%u task=%d pid=%u tid=%u",
      aEvent, (unsigned long long)aRunId, aGeneration, aStartIndex, aCursor,
      aLoadCmapsTask ? 1 : 0, DiagPid(), DiagTid());
}

// Family identity/state events (used by both the loader and the IPC handler).
// Strings are expected to be already-materialised (or "") here; expensive
// resolution lives in the callers, guarded by profiler_is_collecting_markers().
inline void MarkerFamilyEvent(const char* aEvent, uint64_t aRunId,
                              uint64_t aRequestId, uint64_t aOpId,
                              uint32_t aGeneration, uint32_t aFamilyIndex,
                              const char* aKey, const char* aName,
                              uint32_t aFaceCount, bool aInitialized,
                              bool aFullyInitialized, bool aLoadCmaps) {
  FONTINIT_DIAG_MARKER(
      "family ev=%s run=%llu req=%llu op=%llu gen=%u idx=%u faces=%u init=%d "
      "full=%d loadcmaps=%d key=%s name=%s pid=%u tid=%u",
      aEvent, (unsigned long long)aRunId, (unsigned long long)aRequestId,
      (unsigned long long)aOpId, aGeneration, aFamilyIndex, aFaceCount,
      aInitialized ? 1 : 0, aFullyInitialized ? 1 : 0, aLoadCmaps ? 1 : 0,
      aKey ? aKey : "", aName ? aName : "", DiagPid(), DiagTid());
}

// Per-operation events inside gfxPlatformFontList::InitializeFamily, the
// DirectWrite backend and SharedFontList publication/aggregation.
inline void MarkerOpEvent(const char* aEvent, uint64_t aRunId,
                          uint64_t aRequestId, uint64_t aOpId,
                          uint32_t aGeneration, uint32_t aFamilyIndex,
                          uint32_t aFaceIndex, const char* aKey, int32_t aValue1,
                          int32_t aValue2) {
  FONTINIT_DIAG_MARKER(
      "op ev=%s run=%llu req=%llu op=%llu gen=%u idx=%u face=%u "
      "v1=%d v2=%d key=%s pid=%u tid=%u",
      aEvent, (unsigned long long)aRunId, (unsigned long long)aRequestId,
      (unsigned long long)aOpId, aGeneration, aFamilyIndex, aFaceIndex,
      aValue1, aValue2, aKey ? aKey : "", DiagPid(), DiagTid());
}

// Synchronous IPC receiver events (ContentParent::RecvInitializeFamily).
// aSeqno / aChannelHash carry the compound IPC id (see header comment) so a
// handler record can be joined to the transport/dispatch/reply records even
// when several content processes reuse the same numeric seqno.
inline void MarkerHandlerEvent(const char* aEvent, uint64_t aRequestId,
                               int64_t aSeqno, uint64_t aChannelHash,
                               uint32_t aGeneration, uint32_t aFamilyIndex,
                               const char* aKey, bool aLoadCmaps,
                               bool aInitialized, uint32_t aFaceCount) {
  FONTINIT_DIAG_MARKER(
      "recv ev=%s req=%llu seq=%lld chan=%llu gen=%u idx=%u loadcmaps=%d "
      "init=%d faces=%u key=%s pid=%u tid=%u",
      aEvent, (unsigned long long)aRequestId, (long long)aSeqno,
      (unsigned long long)aChannelHash, aGeneration, aFamilyIndex,
      aLoadCmaps ? 1 : 0, aInitialized ? 1 : 0, aFaceCount, aKey ? aKey : "",
      DiagPid(), DiagTid());
}

}  // namespace fontinitdiag
}  // namespace mozilla

#endif  // mozilla_FontInitDiagnostics_h

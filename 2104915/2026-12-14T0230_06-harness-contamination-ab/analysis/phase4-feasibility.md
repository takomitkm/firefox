# Phase 4 — instrumentation feasibility (brief)

Local Gecko build is not practical:
- VS2022 directory exists but no `cl.exe` (C++ workload not installed).
- Only archived per-file source corpus (~5 MB), no full Gecko checkout.
- Rust toolchain exists but irrelevant to C++ gfx/IPDL instrumentation.

Therefore no diagnostic build in this task. Available non-invasive path: Gecko Profiler markers already capture content-side IPC intervals; parent receive/reply timestamps are absent in r1, so exact dispatch boundary remains unmeasured. A future instrumented build would need Mozilla CI/try or a full local checkout with MSVC; not done here.

# Phase 5 — GHA Path B harness audit

Workflow `font-cold.yml` runs `python scripts/run_cold.py`, which launches Firefox with
`--headless --screenshot` and `MOZ_PROFILER_STARTUP/SHUTDOWN`; it does **not** pass
`--remote-debugging-port`, does not create a BiDi session, and issues no `script.evaluate` or
DOM polling. Therefore GHA Path B is genuinely no-BiDi.

Audit of `profile-cold_live_1.json` (fresh windows-latest VM, cold OS font cache):
- parent (top-level thread, pid 8580): sample string hits include `ReadCMAP` 358,
  `InitializeFamily` 24, `Statement::Execute` 13, `RemoteAgent` 1.
- content (proc6 pid 7960): `InitializeFamily` 292, `ReadCMAP` 63.
- No WebSocket/BiDi `script.evaluate` polling samples appear in the parent classification.
- IPC markers: 6 transactions / 294.0 ms (max 197.4 ms) on cold run; warm 4.6/4.3 ms.

Interpretation: the GHA Path B long IPC transactions are associated with visible parent-side
font/cmap work (ReadCMAP/InitializeFamily) in a no-BiDi capture, unlike the original r1 Path A
922.9 ms window, where parent samples showed 0 font frames and 738 BiDi/`StartupCache` samples.
Path B and Path A must remain separate.

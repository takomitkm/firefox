# Firefox Bug 2104915 — 完整诊断构建与单次冷启动取证：本轮结果

## 1. Executive Summary
本轮按任务要求完成了历史证据审计、Bugzilla Comment 1–7 核对、ETL Header 官方 API
解析与自测、FF162 源码符号审计与诊断 instrumentation 方案复核。
**关键阻塞：本机没有可用的 Firefox 优化构建工具链**（无 MSVC cl/link、clang-cl、
mozbuild/mach、无 Firefox 源码树），且本任务未授权校机。因此 §5.3 优化诊断构建 =
**BLOCKED**，§6 唯一一次冷启动捕获 = **NOT RUN**。依据 §10，这两项不得打勾，也不
以 Debug/非优化构建或既有 warm capture 冒充。已产出的全部文本与解析结果在本目录，
原始 ETL/profiler 未改动，未 commit/push（§0 明示"不擅自 commit、push"）。

## 2. Repository / Branch / Commit 状态
见 `git-state.txt`：branch `bug-2104915-artifacts`、HEAD `67f6fc0`、工作区在任务
开始时 clean；`git fetch --all --prune` 经代理超时未完成，`origin/...` 为上次成功
fetch 的本地缓存 ref（与 HEAD 一致）。本轮所有新产物都在未提交的
`2104915/diagnostic-next/` 中。

## 3. 历史证据完整性审计
`2104915/` 下 22 个 session 目录、528 个文件、约 38 MB（fork 侧纯文本）。原始大文件
（7 ETL、10 profiler JSON）保留在本地工作区 `S:/.../fontipc-2104915-etw/etl/`，未覆盖。
完整的 evidence inventory 与 supersession 映射（含逐条 file:line、v1/v2/v3 patch SHA256、
commit 链、GHA run IDs、原始 ETL 路径）见 `evidence-inventory.md`。Hash：wall.js
`6f6f2ecc…`、docs.css `889ffac6…`、live snapshot `32c0f04e…`、repro.html `3d6e7d38…`。

## 4. 已撤回和仍然有效的结论
- 已撤回：Gecko ignores `content-visibility:auto`（Comment 3/7 明确撤回）；
  r1 922.91 ms 归因于 parent 字体初始化（Comment 6 撤回）；"parent 未被采样"
  （Comment 6 撤回：顶层 threads 数组里有 parent GeckoMain）；本地 repro.html 能复现
  929 ms（Comment 5 撤回）。
- 仍有效：r1 有 1 次 922.91 ms 同步 IPC（5914.05–6836.96 ms）、923/930 samples 在
  等待链、Content CPU 增量约 6.6 ms；GHA capture 有 6 次 IPC/294 ms/最大 197.4 ms
  （CSS-family 路径，与 r1 cmap fallback 路径不同）；repro.html 三次冷跑 IPC 总时长
  2.0/4.3/0.3 ms（CPU-bound，不能冒充 font IPC reproducer）；BiDi 干扰高度可疑但未
  证明解释多少 922.91 ms。
- Bugzilla Comment 7（2026-12-14，本地旧 comments.json 缺）：作者再次声明早先归因错误、
  **尚无经证实的根因**，详情迁到 GitHub artifacts 分支。

## 5. ETL Header 与时间戳解析验证
已用 Windows 官方 ETW consumer API（`OpenTraceW`，仅读 header，不 ProcessTrace）读取
全部 7 个 ETL 的完整 `TRACE_LOGFILE_HEADER`（含 union 两解释、TimeZone 全字段）：
见 `etl-header.json` / `etl-integrity.json`。7 个 ETL 全部 `EventsLost=0`、
`BuffersLost=0`、正常关闭（EndTime≠0）、`PerfFreq=10,000,000`、`ReservedFlags=1` =
QPC（Microsoft WNODE_HEADER 编码），`TimeZone.Bias=-480`（UTC+08:00）、
`StandardName=@tzres.dll,-602`，证实 tracerpt 的 `+07:59` 是渲染 bug。
`timestamp_scale = 10^7/PerfFreq = 1.0`。自测 `header-selftest.json`：findall 元组
处理（1/2/3 groups + 空/重复）+ 3 个 ETL header 字段逐项与 tracerpt 独立一致，全部 PASS。
解析器 `scripts/etw_header_reader.py` 记录了 ctypes 结构与 SDK 8 字节布局差异的实测校准依据。

## 6. 诊断构建配置与源代码修改
**BLOCKED**（见 `build-feasibility.txt`）。本机无 MSVC/clang-cl/mozbuild/mach/源码树；
未构建、未生成 mozconfig/build.log，也未应用新 patch。现有 v3 patch
（`session 12/patch/fontinit-diagnostic.v3.patch`，1091 行，经 `PROFILER_MARKER_FMT`
提供 FontInit markers）覆盖 §5.2 的多数点位，但从未编译，历史审计记录其含
`aStartIndex` 编译错误；本轮不把它当可构建版本。符号审计确认 FF162 pin 源中
`InitializeFamily`/`FindFontForChar`/`SearchAllFontsForChar`/`CommonFontFallback`/
`GlobalFontFallback`/`LoadCmapsRunnable`/`ReadCMAP` 的实际位置（见 `source-symbols.txt`）。

## 7. 唯一一次 Cold Start Capture 环境
**NOT RUN**（依赖 §6）。因此 `capture-env.txt`/`capture.log`/`firefox.profile`/
`windows.etl`/`ipc-timeline.csv` 均不存在，不以任何既有 warm/pilot capture 替代。
本机可用：Firefox 162.0（stock）、WPR（System32 wrapper）、OS build 26300；但不具备
诊断 instrumentation 构建，故正式捕获的前提不满足。

## 8–12. Profiler / ETW / IPC 时间线 / 字体路径 / BiDi 干扰排除
**NOT VERIFIED**（无本轮正式捕获）。历史数据已在 §4 与 evidence inventory 中区分
来源/可信度；本轮没有产生可支持新主张的 profiler/ETW 时间线。

## 13. Root Cause 判断及证据等级
**无新根因判断**。截至 Bugzilla Comment 7，作者本人声明尚无经证实的根因。本轮不提前
宣布根因；现有证据只支持"存在一次 922.91 ms 的同步 IPC 等待"和"GHA 路径与 r1 路径
不同"等分层结论。

## 14. 未解决的问题
1. 本机优化诊断构建（工具链与源码树）不可得；需授权的构建环境（校机/CI runner）。
2. 单次冷启动 + 双端（Gecko Profiler + ETW）捕获，严格无 BiDi polling。
3. Parent 端 IPC 收/处理/回复的精确时间与 OS leaf（DirectWrite/cmap/文件 I/O）。
4. BiDi 干扰解释了 922.91 ms 中的多少，仍未量化。

## 15. 文件清单与 SHA256
本轮新产物见 `SHA256SUMS.txt`（对 diagnostic-next/ 内所有新文件计算）；历史原件不改。

## 16. 验收清单
- [x] 已检查本地 git 状态
- [x] 已审计 `2104915/` 全部 528 文件（见 evidence-inventory.md）
- [x] 已读 Bugzilla Comment 1–7（含本地缺的第 7 条）
- [x] 未再使用 content-visibility 根因
- [x] 未混淆 r1 fallback 与 GHA CSS-family 路径
- [x] 未把 sample count 当 IPC count
- [x] 已检查 Parent 顶层 threads（历史结论继承 + Comment 6）
- [x] 已修正 findall 元组处理并通过单测
- [x] 已用官方 API 输出完整 ETL Header（含 union + TimeZone 全字段）
- [x] 已核实 ReservedFlags/ClientContext 编码（1=QPC；tz Bias=-480 实证）
- [x] 已正确处理 timestamp scale 与 RAW_TIMESTAMP 区分
- [x] 已检查 EventsLost/BuffersLost（7 ETL 全 0）
- [ ] **BLOCKED** 已构建优化诊断版本（本机无工具链/源码树）
- [ ] **BLOCKED** 诊断 marker 不改变 IPC 行为（未构建，无法验证）
- [ ] **NOT RUN** 唯一一次完整冷启动捕获
- [ ] **NOT VERIFIED** Profiler/ETW 时间线在本轮关联
- [ ] **NOT VERIFIED** 本轮无 BiDi 轮询（无本轮捕获）
- [ ] **NOT VERIFIED** Parent/Content 双端证据（仅历史证据继承）
- [ ] **NOT VERIFIED** OS-level cache 是否 cold（无本轮捕获；历史 warm/cold 已区分）
- [x] 所有本轮新产物保留并计算 SHA256

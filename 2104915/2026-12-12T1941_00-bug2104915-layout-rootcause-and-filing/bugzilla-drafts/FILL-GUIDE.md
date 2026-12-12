# Bugzilla 填写指引（针对 Mozilla 新版 Enter Bug 表单）

## 最简单：切到标准表单

你截图里那个表单底部有一行 **"Switch to the standard bug entry form"**（切换
到标准 bug 表单），**点它**。标准表单的字段和 `new-bug-draft.md` 顶部的元数据
一一对应，照抄即可：

| 标准表单字段 | 填什么 |
|---|---|
| Product | Core（已选） |
| Component | **Layout** |
| Version | Firefox 162（下拉里没有就选 `unspecified` / `trunk`，正文里已写 162） |
| Severity | S3（normal） |
| Summary | 抄 `new-bug-draft.md` 的 `## Summary` 下面那**一行**（145 字符，别把整段说明贴进去；Bugzilla 上限 255 字符） |
| Description / Details | 从 `## User Story` 开始，把下面所有 `##` 段落全文粘贴（Markdown 支持） |
| Keywords | `perf main-thread`（若下拉支持多选） |
| Whiteboard | `[content-visibility][large-dom][reflow]` |
| Attachment | 点附件区，上传 `repro.html` + `SHA256SUMS.txt`（描述里写 "JS-free self-contained repro + immutable evidence hashes"） |
| See Also | 填 `1521955`（字段在标准表单下方，或 Advanced 区） |
| Blocks / Depends | 留空 |
| CC / needinfo | 正文末尾已写"please needinfo/CC layout + content-visibility owners"，可先不填具体人，triage 会分 |

提交后**把 bug 号记下来**（下一步评论 1521955 要用）。

---

## 如果坚持用新版引导表单（3 步）

1. **Step 1 Select a product**：Product 选 Core → Component 选 **Layout** →
   "Find similar issues" 那一步不用改什么（我已经替你查重过了：1521955 弱关联，
   无整链路重复 bug）。
2. **Step 2 Enter details**：新版把字段藏在带 `*` 的折叠行里，逐项点开填：
   - 第一个带 `*` 的文本框 = **Summary**：填 Summary 那一行
   - 第二/第三个带 `*` 的大框 = **Description / Steps to Reproduce**（有
     `Edit` / `Preview` 按钮的多行框）：把草稿从 `## User Story` 到结尾全文
     粘贴到主描述框；若它要求分别填 "Steps to reproduce / Actual /
     Expected"，就按草稿里同名 `##` 段落分别粘过去
   - 剩下的 `*` 若标着 Severity / Version，按上表填
   - **Attachment**：点 `Attachment` 那一行，选 `repro.html` 和
     `SHA256SUMS.txt` 两个文件
   - **Additional Details**：粘一句 "All evidence is pinned to sha256 hashes
     in SHA256SUMS.txt; see Real site and immutable evidence section."
3. **Step 3 Review/Submit**：确认 Component=Layout、附件两个文件在、See also
   1521955（若表单有该字段），提交。

> 新版引导表单有些字段（如 Whiteboard/Keywords/See also）根本不让你填，
> **没关系**——提交后打开 bug → 点 `Edit` 或用 REST 再补也行，triage 不在意
> 这些初始元数据。核心是 Summary/Description/Component/附件对了。

## "* Type": defect / enhancement / task 怎么选

选 **`defect`**（默认已选中的就是它，别改）。

理由：你报的是"已有 `content-visibility: auto` 属性，但首次布局没有按预期
跳过 off-screen 子树、导致多秒卡顿"——这是**现有功能行为不符预期**，属于
defect。对照 Bugzilla 实例：Bug 1798813（content-visibility 的 spec 行为不符）
和 Bug 1521955（ContentSink 该让出却没让出）都是 `defect`；只有 Bug 1660384
"Implement CSS Containment content-visibility" 这种**从零实现新属性**才是
`enhancement`。你的 bug 不是"请新增一个属性"，所以 defect。

`task` 是给内部工程任务用的（重构、基础设施），不要选。

## "Request information from"（needinfo）怎么填

**建议：留空，不要选人。** 我查过 Bugzilla：content-visibility 相关 32 个 bug
里 30 个的 assignee 是 `nobody@mozilla.org`，主 implement 跟踪 bug 1660384
也是 NEW/nobody；这块**没有明确的单一 owner**。你如果随便 needinfo 一个
2019 年碰过 parser 的人（smaug），可能会打扰到不涉及 layout/content-visibility
的人，反而拖慢 triage。

让 Bugzilla 按 **Component: Layout** 自动进 triage 队列就行。草稿正文末尾已经
写了 "please needinfo/CC the layout + content-visibility owners; triage can
redirect"，triage 会挑人。

如果你**非要填一个**（比如表单不让空着），选：
- `dholbert@mozilla.org`（Daniel Holbert）——他在 content-visibility 的 WPT
  bug 1798813 的 CC 里，是 Layout 组件长期活跃的人，且习惯接这类 spec/WPT
  问题；在正文里写一句 "needinfo for initial triage/redirect, not claiming
  ownership"。

**不要选** smaug（1521955 是 parser 让出，跟这个 content-visibility bug 不是
同一机制）或 nobody（等于没选）。提交后如果我上面说的"正文末尾那句"还在，
其实就已经 Broadly request 了，不必用这个字段。


---

## 发布后（别忘了）

拿到新 bug 号 `<NEW_BUG_ID>` 后：
1. 打开 [comment-1521955-draft.md](comment-1521955-draft.md)，把里面所有
   `<NEW_BUG_ID>` 替换成真实号码。
2. 到 https://bugzilla.mozilla.org/show_bug.cgi?id=1521955 评论区粘贴。
3. （可选）回到新 bug，用 `Edit` 把 Whiteboard/Keywords/See also 补上。

我没有替你提交任何东西；所有内容你审过再发。

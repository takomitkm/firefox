# 提交后用评论/Edit 补充什么

## 最重要结论

**元数据（Whiteboard / Keywords / See Also / CC / Severity / Component）评论补不了**——
评论只是文字，不会写进 Bugzilla 的字段。这些要么在表单里填，要么提交后用
`Edit` / REST 改。描述里漏掉的文字信息，才可以用评论补。

---

## A. 可以用评论补（文字信息）

### A1. profiler.firefox.com 分享链接（最值得补）

如果提交时还没把 profile 传到 profiler.firefox.com，提交后评论一条：

```
Profiler link (trimmed to the load window, saved profile so the URL is immutable):
<PASTE_PROFILER_LINK_HERE>

This is the same capture summarized in the Description. The raw JSON is ~330MB
so I did not attach it; the saved profiler link contains the sampled stacks and
the Styles/Reflow/DoFlushPendingNotifications markers cited above.
```

> 注意：profiler.firefox.com 保存后的链接是不可变的，符合"证据固定"要求。
> 不要只贴本地文件路径。

### A2. triage 可能需要的一句话提醒（可选）

如果你发现 Component 选错了（比如表单没让你选 Layout，落到了 Core 默认组件），
评论一条：

```
Component note: I believe this belongs to Layout / content-visibility, not the
HTML parser. The parser's 30ms yield budget works correctly here (tree-op
batches land at 30.0–30.4ms); the stall is the single initial reflow of the
already-parsed DOM.
```

### A3. 你的网页侧修复链接（可选，不要写成"已修复内核"）

如果你想让 Mozilla 知道"网页侧已有 workaround"，评论：

```
A page-side workaround exists (server-side pagination to 100 rows): the same
page's DOM drops from ~82k descendants to ~11k descendants and the stall
disappears (A/B numbers are in the Description). This does not change the
underlying Gecko behaviour reported here.
```

**不要**在评论里说"作者已修"/"issue 已关"，那会把焦点从内核 bug 上移开。

---

## B. 必须用 Edit / REST 补（评论补不了）

提交后打开 bug，点 **Edit bug**（或 `https://bugzilla.mozilla.org/show_bug.cgi?id=<ID>` 页面上的 Edit），把下面字段补上；如果表单没给这些字段，用 REST 也行（但需要 API key）：

| 字段 | 值 | 为什么重要 |
|---|---|---|
| **Component** | Layout | 若提交时落到 Core 默认组件，一定要改。这是分给对的人的关键 |
| **Whiteboard** | `[content-visibility][large-dom][reflow]` | triage 检索用 |
| **Keywords** | `perf`, `main-thread` | 性能标签 |
| **See Also** | `1521955` | 交叉引用（新 bug 里填，不是 1521955 里填） |
| **Severity** | S3 | 若表单没让选 |
| **CC** | `dholbert@mozilla.org` | 可选；content-visibility 的 WPT bug 1798813 的 CC，Layout 活跃人。**别 CC smaug**——他那是 parser 让出，不同机制 |

Version 选 `unspecified` 可接受（正文里写了 Firefox 162）。

---

## C. 1521955 的评论（新 bug 拿到号之后）

这个**一定要做**（你之前定的路线 B→A 顺序）：
1. 打开 `comment-1521955-draft.md`，把 `<NEW_BUG_ID>` 换成真实号码。
2. 到 https://bugzilla.mozilla.org/show_bug.cgi?id=1521955 评论。
3. 评论里**不要**要求改 1521955 的状态/assignee/dependencies，只交叉引用。

---

## D. 什么**不要**补

- 不要把 330MB 原始 profile 当附件传（Bugzilla 附件上限、triage 也不会下）。
- 不要贴"整个 Windows 卡死、换不了窗口"作为核心论据，除非你有 OS 侧 ETW/
  资源监视器证据。Firefox profile 只证明内容进程主线程不可中断，父/UI 进程
  没有 Sync/Wait 标记。正文里已经有安全的表述。
- 不要贴会变的线上 URL 当证据引用（比如"当前线上有多少行"）。所有证据引用
  都已经用 sha256 固定；如果后续要补图/补数字，同样附上文件 hash。

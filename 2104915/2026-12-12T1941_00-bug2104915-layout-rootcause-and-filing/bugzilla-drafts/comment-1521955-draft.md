# Draft — comment on Bug 1521955 (Route A) — REWRITTEN

Post at: https://bugzilla.mozilla.org/show_bug.cgi?id=1521955
Only AFTER the new bug (Route B) exists; replace `<NEW_BUG_ID>` with its number.
Do NOT change this bug's status/assignee/dependency — comment only.

---

Comment text:

Updating for cross-reference: I ran into a related but distinct case of a large
server-rendered DOM stalling the content-process main thread, and filed it as
Bug <NEW_BUG_ID>. I'm not asking to change this bug — the mechanism here is
different.

This bug is about interrupting **DOM creation** (RunFlushLoop after a
parser-blocking script, pending vsync). In my case the parser's chunking
actually works as designed: `HTMLParserTreeOps` batches land at ~30ms, matching
`content.sink.perf_parse_time`. The stall is in the **single initial layout**
afterwards: 88 tables / ~3,484 rows under `content-visibility: auto` are
frame-constructed and reflowed in one uninterrupted `DoFlushPendingNotifications`
(929/930 CPU samples in that window had reflow frames), with JavaScript
disabled. Blink lays out the same page as many small per-part Layout events
(~3ms median, spread over the load). Bug <NEW_BUG_ID> is about that
`content-visibility` / first-layout behaviour, not about the parser yield
budget this bug tracks.

The common theme is only that Gecko keeps more work on the synchronous main
thread than Blink does in this scenario. Linking so triage can decide whether
the two should be fixed together; no action requested on 1521955 itself.

---

Rationale (for you, do NOT paste):

- The earlier draft said "same missing lever / worth fixing together". That
  was wrong once the root cause was pinned to content-visibility skip
  behaviour rather than the parser yield budget.
- Keep the comment short and disclaiming. The point is ONLY to cross-link and
  show you did the homework, not to pull focus from smaug's 2019 patch.
- Do not set see_also/depends_on from here; do that in the NEW bug (already in
  that draft's metadata).

"""Generate a minimal, self-contained, JavaScript-free repro.html.

Goal: reproduce Firefox's main-thread stall when loading a large server-rendered
DOM of tables under `content-visibility: auto`, without needing usemagpie.ai.

This mirrors the real usemagpie.ai/docs/contributors wall: N parts of M rows,
each row two columns (a person cell + a release list cell with a nested
<details> for overflow), all in the initial HTML. No JS. Run:

    python gen_repro.py > repro.html

Tune PARTS/ROWS to make it lighter or heavier. Defaults approximate the live page
(88 parts x ~40 rows ~= 3,484 rows, ~81k descendants).
"""
import sys

PARTS = 88
ROWS = 40          # rows per part
SHOWN = 3
H = 7360           # --h guess px (per part); matches the real page

def person_cell(i):
    # ~20% of rows have >SHOWN items -> a nested <details>, matching the live
    # page (631 details / ~3,484 rows). The rest stay compact.
    n = SHOWN if (i % 5) else SHOWN + 1
    head = "".join(f"<li><a href='#'>v0.1.{n}</a> change {j}</li>" for j in range(min(n, SHOWN)))
    rest = n - SHOWN
    details = (f"<details><summary>{rest} more</summary><ul>"
               + "".join(f"<li>extra {j}</li>" for j in range(rest)) + "</ul></details>") if rest > 0 else ""
    name = f"contributor{i}"
    return (f'<td><div class="cw-who"><span class="cw-av">{name[0].upper()}</span>'
            f'<div><b>{name}</b> <span class="cw-count">{n}</span></div></div></td>'
            f'<td><ul>{head}</ul>{details}</td>')

def main():
    out = [
        '<!doctype html><meta charset="utf-8">',
        '<title>large server-rendered content-visibility wall (no JS)</title>',
        '<style>',
        'body{font:14px/1.4 system-ui;margin:2rem auto;width:min(1180px,92vw);color:#222}',
        '.cw-part{content-visibility:auto;contain-intrinsic-size:auto '+str(H)+'px}',
        '.cw-part.cw-drawn{content-visibility:visible}',
        '@media(max-width:600px){.cw-part{contain-intrinsic-size:auto calc('+str(H)+'px * 1.9)}}',
        'table.cw{table-layout:fixed;width:100%;border-collapse:collapse;margin:0 0 20px}',
        '.cw-c1{width:13em}',
        'td,th{border-bottom:1px solid #ddd;padding:6px 8px;text-align:left;vertical-align:top}',
        'th{background:#f6f6f6}',
        '.cw ul{margin:0;padding:0;list-style:none}',
        '.cw li{margin:0 0 4px}',
        '.cw-who{display:flex;align-items:flex-start;gap:8px}',
        '.cw-av{flex:none;width:24px;height:24px;border-radius:50%;background:#eee;display:inline-grid;place-items:center;font-size:11px;font-weight:600}',
        '.cw-count{color:#888;font-size:12px}',
        'a{color:#1d6fa6;text-decoration:none}',
        '</style>',
        '<h1>contributors wall (no JavaScript)</h1>',
        '<p>Large server-rendered DOM: %d tables under `content-visibility: auto`. '
        'Load this page in Firefox with the profiler (MOZ_PROFILER_STARTUP=1) and watch the '
        'content-process main thread during the initial load.</p>' % PARTS,
        '<div class="table-wrap">',
    ]
    row_id = 0
    for p in range(PARTS):
        head = ('<thead><tr><th>Who</th><th>What came of it, newest first</th></tr></thead>' if p == 0 else '')
        cells = []
        for _ in range(ROWS):
            cells.append('<tr id="c%d">%s</tr>' % (row_id, person_cell(row_id)))
            row_id += 1
        out.append('<div class="cw-part" style="--h:%dpx"><table class="cw">'
                   '<colgroup><col class="cw-c1"><col></colgroup>%s<tbody>%s</tbody></table></div>'
                   % (H, head, "".join(cells)))
    out.append('</div>')
    sys.stdout.write("\n".join(out))

if __name__ == "__main__":
    main()

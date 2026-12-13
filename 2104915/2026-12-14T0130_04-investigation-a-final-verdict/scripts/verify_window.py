"""Independent verification of the 929ms window in profile-runr1.json.

Fully independent decoder: reads the columnar profile schema, finds content-process
GeckoMain threads, extracts stacks in the [w0,w1] window, and applies an address->symbol
map if provided. Counts per-frame leaf/full-chain membership.

Usage: python verify_window.py <profile.json> <w0_ms> <w1_ms> [symfile.json]
"""
import json, sys
from collections import Counter

def col_rows(container):
    """Return (schema, list_of_rows) for a columnar container (dict with data/schema)."""
    if isinstance(container, dict) and 'data' in container:
        return container['schema'], container['data']
    return None, container

def decode_stack(sidx, sdata, ss, frame_of):
    out = []
    seen = set()
    s = sidx
    while s is not None and s >= 0 and s < len(sdata) and s not in seen:
        seen.add(s)
        row = sdata[s]
        fi = row[ss.get('frame', 1)]
        out.append(frame_of(fi))
        s = row[ss.get('prefix', 0)]
    return out

def main():
    path = sys.argv[1]; w0 = float(sys.argv[2]); w1 = float(sys.argv[3])
    symfile = sys.argv[4] if len(sys.argv) > 4 else None
    syms = json.load(open(symfile)) if symfile else {}
    prof = json.load(open(path, encoding='utf-8'))
    total_in_window = 0
    for pi, p in enumerate(prof['processes']):
        for ti, t in enumerate(p['threads']):
            strings = t.get('stringTable', [])
            ft = t.get('frameTable'); fdata = ft['data']; fs = ft['schema']
            stk = t.get('stackTable'); sdata = stk['data']; ss = stk['schema']
            sam = t.get('samples'); sams, samdata = col_rows(sam)
            if not samdata: continue
            ti_idx = sams.get('time', 1)
            cpu_idx = sams.get('threadCPUDelta')
            stack_idx = sams.get('stack', 0)

            def frame_loc(fi):
                if fi is None: return '?'
                row = fdata[fi]
                li = row[fs.get('location', 0)]
                loc = strings[li] if isinstance(li, int) and 0 <= li < len(strings) else str(li)
                # loc may be "libaddr (module+0x...)" or just the libaddr string
                return loc

            # frame -> raw address (location string before space)
            def frame_addr(fi):
                if fi is None: return None
                row = fdata[fi]
                li = row[fs.get('location', 0)]
                loc = strings[li] if isinstance(li, int) and 0 <= li < len(strings) else str(li)
                a = loc.split()[0] if loc.split() else loc
                return a

            def sym_of(fi):
                a = frame_addr(fi)
                if a and a in syms: return syms[a]
                return None

            window_rows = []
            for row in samdata:
                if not isinstance(row, list): continue
                tv = row[ti_idx] if ti_idx < len(row) else None
                if not isinstance(tv, (int, float)): continue
                if w0 <= tv <= w1:
                    window_rows.append(row)

            if not window_rows:
                continue
            cnt = Counter()
            chain_cnt = Counter()
            cpu_sum = 0.0
            for row in window_rows:
                cpu = row[cpu_idx] if cpu_idx is not None and cpu_idx < len(row) else 0
                if isinstance(cpu, (int, float)): cpu_sum += cpu
                si = row[stack_idx] if stack_idx < len(row) else None
                stack = decode_stack(si, sdata, ss, frame_loc)
                for f in stack:
                    cnt[f] += 1
                # leaf-most frame and full chain
                if stack:
                    chain_cnt['.'.join(stack[-4:])] += 1
            print(f'== proc{pi}/t{ti} {t.get("processType")} pid={t.get("pid")} samples_in_window={len(window_rows)} cpu_us_sum={cpu_sum}')
            for f, c in cnt.most_common(25):
                print(f'   {c:6d}  {f[:150]}')
            # leaf symbol composition using sym map
            if syms:
                leafcnt = Counter()
                for row in window_rows:
                    si = row[stack_idx] if stack_idx < len(row) else None
                    stack = decode_stack(si, sdata, ss, frame_loc)
                    # find deepest symbol-resolved frame
                    leaf = None
                    for f in reversed(stack):
                        pass
                    # resolve by address
                    leaf_sym = None
                    s = si; seen = set()
                    frames = []
                    while s is not None and s >= 0 and s < len(sdata) and s not in seen:
                        seen.add(s); r = sdata[s]; frames.append(r[ss.get('frame',1)]); s = r[ss.get('prefix',0)]
                    for fi in frames:
                        sy = sym_of(fi)
                        if sy: leaf_sym = sy
                    if leaf_sym:
                        leafcnt[leaf_sym] += 1
                    else:
                        leafcnt['<unresolved>'] += 1
                print('   -- leaf symbol distribution (deepest resolved frame) --')
                for f, c in leafcnt.most_common(30):
                    print(f'   {c:6d}  {f[:130]}')

if __name__ == '__main__':
    main()

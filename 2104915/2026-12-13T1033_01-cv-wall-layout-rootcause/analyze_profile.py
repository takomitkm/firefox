import json, sys
from collections import defaultdict
path = sys.argv[1]
d = json.load(open(path, encoding='utf-8'))
def analyze(d):
    out=[]
    for pi,p in enumerate(d['processes']):
        for ti,t in enumerate(p['threads']):
            st=t.get('stringTable',[])
            mk=t.get('markers',{}).get('data',[])
            starts=defaultdict(list); ends=defaultdict(list); intervals=[]
            for row in mk:
                if not isinstance(row,list): continue
                n = st[row[0]] if isinstance(row[0],int) else str(row[0])
                s,e,ph = row[1], row[2], (row[3] if len(row)>3 else None)
                if ph==2 and isinstance(s,(int,float)): starts[n].append(s)
                elif ph==3 and isinstance(e,(int,float)): ends[n].append(e)
                elif ph==1 and isinstance(s,(int,float)) and isinstance(e,(int,float)) and e>=s:
                    intervals.append((n,e-s))
            for n in starts:
                ss=sorted(starts[n]); ee=sorted(ends.get(n,[]))
                # pair in order: each start with the next end >= start
                used=set()
                for s0 in ss:
                    cand=[(i,e0) for i,e0 in enumerate(ee) if i not in used and e0>=s0]
                    if cand:
                        i,e0=cand[0]; used.add(i)
                        intervals.append((n,e0-s0))
            if intervals:
                agg=defaultdict(list)
                for n,dur in intervals: agg[n].append(dur)
                out.append((pi,ti,t.get('name',''),agg))
    return out
res=analyze(d)
print('=== %s ===' % path)
for pi,ti,name,agg in res:
    keys=[k for k in agg if any(x in k for x in ('Reflow','Styles','ContentRange','ContentInserted','Restyle','Frame','DoFlush'))]
    if not keys: continue
    print('--- proc%d/t%d %s ---' % (pi,ti,name[:24]))
    for k in sorted(keys, key=lambda k:-sum(agg[k]))[:8]:
        ds=agg[k]
        print('   total=%9.1fms n=%-4d max=%8.1f  %s' % (sum(ds),len(ds),max(ds),k[:60]))

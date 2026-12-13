"""Reliable per-run analysis: pick proc/thread with the most Reflow+Styles samples,
use marker interval pairing (phase 2 start / phase 3 end) from analyze_profile logic."""
import json, os, sys
from collections import defaultdict
RES=r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\bug-2104915\bench-results"
run=sys.argv[1]
m=json.load(open(os.path.join(RES,'matrix-%s.json'%run),encoding='utf-8'))
def intervals(mk,st):
    starts=defaultdict(list); ends=defaultdict(list); out=defaultdict(list)
    for row in mk:
        if not isinstance(row,list): continue
        n=st[row[0]] if isinstance(row[0],int) else str(row[0])
        s,e,ph=row[1],row[2],(row[3] if len(row)>3 else None)
        if ph==2 and isinstance(s,(int,float)): starts[n].append(s)
        elif ph==3 and isinstance(e,(int,float)): ends[n].append(e)
        elif ph==1 and isinstance(s,(int,float)) and isinstance(e,(int,float)) and e>=s: out[n].append(e-s)
    for n in starts:
        ss=sorted(starts[n]); ee=sorted(ends.get(n,[])); used=set()
        for s0 in ss:
            cand=[(i,e0) for i,e0 in enumerate(ee) if i not in used and e0>=s0]
            if cand:
                i,e0=cand[0]; used.add(i); out[n].append(e0-s0)
    return out
for rec in m['results']:
    p=rec['profile']
    if not p or not os.path.exists(p): print('%s NO PROFILE'%rec['tag']); continue
    d=json.load(open(p,encoding='utf-8'))
    # choose thread: max (reflow samples+styles samples)
    best=None
    for pi,proc in enumerate(d['processes']):
        for ti,t in enumerate(proc['threads']):
            sdata=t.get('samples',{}).get('data',[]); stk=t.get('stackTable',{}).get('data',[])
            ft=t.get('frameTable',{}).get('data',[]); st=t.get('stringTable',[])
            nref=nsty=0
            for row in sdata:
                if not isinstance(row,list) or len(row)<2 or row[0] is None: continue
                si=row[0]; dep=0
                while si is not None and dep<100:
                    e=stk[si]; fi=e[1] if isinstance(e,list) else e.get('frame')
                    if fi is not None:
                        s=st[ft[fi][0]] if isinstance(ft[fi],list) and isinstance(ft[fi][0],int) and ft[fi][0]<len(st) else ''
                        if 'Reflow' in s: nref+=1; break
                        if 'Styles' in s: nsty+=1; break
                    si=e[0] if isinstance(e,list) else e.get('prefix'); dep+=1
            if best is None or nref+nsty>best[0]: best=(nref+nsty,pi,ti,nref,nsty)
    _,pi,ti,nref,nsty=best
    t=d['processes'][pi]['threads'][ti]; st=t.get('stringTable',[])
    iv=intervals(t.get('markers',{}).get('data',[]),st)
    reflow=iv.get('Reflow (interruptible)',[])+iv.get('Reflow (sync)',[])
    styles=iv.get('Styles',[])
    print('%-28s proc%d/t%d samples(r=%d,s=%d) reflow_sum=%7.1f max=%7.1f n=%3d styles_sum=%7.1f max=%7.1f wall=%5.1f'%(
        rec['tag'],pi,ti,nref,nsty,sum(reflow),max(reflow) if reflow else 0,len(reflow),
        sum(styles),max(styles) if styles else 0,rec['wall']))

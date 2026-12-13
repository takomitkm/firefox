"""Extract per-run layout/style metrics from matrix profiles."""
import json, os, sys
from collections import Counter
RES=r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\bug-2104915\bench-results"
run=sys.argv[1]
m=json.load(open(os.path.join(RES,'matrix-%s.json'%run),encoding='utf-8'))
for rec in m['results']:
    p=rec['profile']
    if not p or not os.path.exists(p):
        print('%s NO PROFILE'%rec['tag']); continue
    d=json.load(open(p,encoding='utf-8'))
    best=None
    for pi,proc in enumerate(d['processes']):
        for ti,t in enumerate(proc['threads']):
            st=t.get('stringTable',[]); mk=t.get('markers',{}).get('data',[])
            reflow=[]; styles=[]
            for row in mk:
                if not isinstance(row,list): continue
                n=st[row[0]] if isinstance(row[0],int) else str(row[0])
                s,e=row[1],row[2]
                if not isinstance(e,(int,float)) or e<s: continue
                if n=='Reflow (interruptible)' and e-s>0: reflow.append(e-s)
                if n=='Styles' and e-s>0: styles.append(e-s)
            rs=sum(reflow); ss=sum(styles)
            if best is None or rs>best[0]: best=(rs,ss,max(reflow) if reflow else 0,max(styles) if styles else 0,pi,ti)
    if best:
        print('%-28s reflow=%7.1f max=%6.1f  styles=%7.1f max=%6.1f  wall=%5.1f load=%s'%(
            rec['tag'],best[0],best[2],best[1],best[3],rec['wall'],rec['cpu_load']))

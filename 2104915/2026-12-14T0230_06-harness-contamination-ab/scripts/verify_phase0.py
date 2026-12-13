import json, collections, os
P=r'S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\profile-runr1.json'
d=json.load(open(P,encoding='utf-8'))
out={}
# 1 content IPC marker: proc4
ct=d['processes'][4]['threads'][0]; st=ct['stringTable']
pairs=[]
for r in ct['markers']['data']:
    if not isinstance(r,list): continue
    n=st[r[0]] if isinstance(r[0],int) and r[0]<len(st) else str(r[0])
    if n!='PContent::Msg_InitializeFamily': continue
    ph=r[3] if len(r)>3 else None
    if ph==2: pairs.append(['S',r[1]])
    elif ph==3: pairs.append(['E',r[2]])
# pair nearest E>=S, identify longest
s=[x[1] for x in pairs if x[0]=='S']; e=[x[1] for x in pairs if x[0]=='E']
longest=(0,0,0)
for s0 in s:
    es=[x for x in e if x>=s0]
    if es:
        e0=min(es)
        if e0-s0>longest[2]: longest=(s0,e0,e0-s0)
out['content_ipc']={'start':longest[0],'end':longest[1],'duration':longest[2],
                    'all_starts_last':s[-5:],'all_ends_last':e[-5:]}
# DoFlush interval >500
fl=[]
for r in ct['markers']['data']:
    if not isinstance(r,list): continue
    n=st[r[0]] if isinstance(r[0],int) and r[0]<len(st) else str(r[0])
    if n=='DoFlushPendingNotifications' and isinstance(r[1],(int,float)) and isinstance(r[2],(int,float)):
        if r[2]-r[1]>500: fl.append((r[1],r[2],r[2]-r[1]))
out['doflush_long']=fl
# 2 parent top-level thread
pt=d['threads'][0]
pt_times=[r[1] for r in pt['samples']['data'] if isinstance(r,list) and len(r)>1 and isinstance(r[1],(int,float))]
out['parent']={'pid':pt.get('pid'),'name':pt.get('name'),'samples':len(pt_times),
               'first':min(pt_times),'last':max(pt_times),
               'samples_in_window':sum(1 for x in pt_times if longest[0]<=x<=longest[1])}
# root/process sample comparison
out['proc0']={'pid':d['processes'][0]['threads'][0].get('pid'),
              'last':max([r[1] for r in d['processes'][0]['threads'][0]['samples']['data'] if isinstance(r,list) and len(r)>1 and isinstance(r[1],(int,float))])}
# 3 parent classification using saved symbol map
sym=json.load(open(r'S:\apps\llm\agentwork\.tmp\fontipc-parent-investigation\analysis\parent-9229-sym.json',encoding='utf-8'))
ft=pt['frameTable']['data']; stk=pt['stackTable']['data']; st2=pt['stringTable']
def nm(fi):
    f=ft[fi]; loc=f[0] if isinstance(f,list) else None
    s=st2[loc] if isinstance(loc,int) and loc<len(st2) else str(loc)
    if isinstance(s,str) and s.startswith('0x'): return sym.get(s,s)
    return s
pats=['Statement::Execute','WebSocket','ContentParent','InitializeFamily','gfxPlatformFontList']
cnt=collections.Counter(); ranges=collections.defaultdict(lambda:[1e18,-1]); cpu=collections.Counter()
for r in pt['samples']['data']:
    if not isinstance(r,list) or len(r)<2 or r[0] is None: continue
    ts=r[1]
    if not (longest[0]<=ts<=longest[1]): continue
    if len(r)>4 and isinstance(r[4],(int,float)): cpu['all']+=r[4]
    si=r[0]; ch=[]; dep=0
    while si is not None and dep<200:
        e=stk[si]; fi=e[1] if isinstance(e,list) else e.get('frame')
        if fi is not None: ch.append(nm(fi))
        si=e[0] if isinstance(e,list) else e.get('prefix'); dep+=1
    key='other'
    for p in pats:
        if any(p in c for c in ch): key=p; break
    cnt[key]+=1
    ranges[key][0]=min(ranges[key][0],ts); ranges[key][1]=max(ranges[key][1],ts)
    if len(r)>4 and isinstance(r[4],(int,float)): cpu[key]+=r[4]
out['parent_classification']={'counts':dict(cnt),'ranges':{k:v for k,v in ranges.items()},
                              'cpu_ns':{k:v for k,v in cpu.items()},'cpu_ms':{k:v/1e6 for k,v in cpu.items()}}
json.dump(out,open('analysis/phase0-verification.json','w',encoding='utf-8'),indent=1)
print(json.dumps(out,indent=1)[:3500])

import json, collections
d=json.load(open(r'S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\profile-runr1.json',encoding='utf-8'))
sym=json.load(open('analysis/parent-9229-sym.json',encoding='utf-8'))
t=d['threads'][0]; st=t['stringTable']; ft=t['frameTable']['data']; stk=t['stackTable']['data']; sdata=t['samples']['data']
def nm(fi):
    f=ft[fi]; loc=f[0] if isinstance(f,list) else None
    s=st[loc] if isinstance(loc,int) and loc<len(st) else str(loc)
    if isinstance(s,str) and s.startswith('0x'): return sym.get(s,s)
    return s
patterns=['Statement::Execute','EnsureBookmarkRoots','GetDBConn','VisitURI','WebSocket','CreateAndDispatchMessageEvent',
 'StartupCache','InitializeFamily','ContentParent','gfxPlatformFontList','MessagePump','NtCreateFile','NtWriteFile','WaitFor']
cnt=collections.Counter(); anyhit=collections.Counter()
by_time=collections.defaultdict(collections.Counter)
for row in sdata:
    if not isinstance(row,list) or len(row)<2 or row[0] is None: continue
    if not (5914<=row[1]<=6837): continue
    si=row[0]; ch=[]; dep=0
    while si is not None and dep<200:
        e=stk[si]; fi=e[1] if isinstance(e,list) else e.get('frame')
        if fi is not None: ch.append(nm(fi))
        si=e[0] if isinstance(e,list) else e.get('prefix'); dep+=1
    key=None
    for p in patterns:
        if any(p in c for c in ch): key=p; break
    key=key or 'other'
    cnt[key]+=1; by_time[int(row[1]//100)*100][key]+=1
    for p in patterns:
        if any(p in c for c in ch): anyhit[p]+=1
print('=== primary classification (first matching pattern) ===')
for k,v in cnt.most_common(): print('  %5d %s'%(v,k))
print('\n=== any-hit (not exclusive) ===')
for k,v in anyhit.most_common(): print('  %5d %s'%(v,k))
print('\n=== by 100ms ===')
for t0 in sorted(by_time): print('  %5d %s'%(t0,dict(by_time[t0])))

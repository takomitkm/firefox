import json
P=r'S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\profile-runr1.json'
d=json.load(open(P,encoding='utf-8'))
# identify parent: browser process typically has most libs, pages; check meta/pages labels and proc types
print('=== top meta ===')
meta=d.get('meta',{})
for k in ['product','processType','platform','os','interval','features','presymbolicated','profilingStartTime','shutdownTime']:
    if k in meta: print(' ',k,str(meta[k])[:180])
print('pages:',[ (p.get('url','')[:80],p.get('innerWindowID')) for p in d.get('pages',[])[:5]])
# per process: PID, type, lib names hint, marker time range & counts after 1940
for pi,p in enumerate(d['processes']):
    t=p['threads'][0]
    st=t.get('stringTable',[]); mk=t.get('markers',{}).get('data',[])
    times=[]
    names={}
    for row in mk:
        if not isinstance(row,list): continue
        n=st[row[0]] if isinstance(row[0],int) and row[0]<len(st) else str(row[0])
        s=row[1]
        if isinstance(s,(int,float)):
            times.append(s); names[n]=names.get(n,0)+1
    after=[x for x in times if 5914<=x<=6837]
    print('\nproc%d pid=%s type=%s markers=%d first=%.0f last=%.0f markers_in_9229_window=%d'%(
        pi,p.get('info',{}).get('pid') or t.get('pid'), (p.get('meta',{}) or {}).get('processType'),
        len(mk), min(times) if times else -1, max(times) if times else -1, len(after)))
    if pi in (0,1,2,4):
        top=sorted(names.items(),key=lambda x:-x[1])[:5]
        print('   top markers:',[(n[:40],c) for n,c in top])

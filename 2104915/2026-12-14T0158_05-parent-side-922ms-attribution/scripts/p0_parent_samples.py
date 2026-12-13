"""P0: diagnose parent sample stream in r1 profile. Read-only."""
import json, sys
P=r'S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\profile-runr1.json'
d=json.load(open(P,encoding='utf-8'))
print('=== profile top-level keys:', list(d.keys()))
print('processes:', len(d['processes']))
for pi,p in enumerate(d['processes']):
    meta=p.get('meta',{}) or {}
    info=p.get('info',{}) or {}
    label=info.get('processName') or meta.get('processName') or ''
    threads=p.get('threads',[])
    print('\n--- proc%d meta.product=%s type=%s pid=%s threads=%d ---'%(
        pi, meta.get('product'), meta.get('processType'), info.get('pid') or (threads[0].get('pid') if threads else '?'), len(threads)))
    for ti,t in enumerate(threads):
        name=t.get('name','')
        sdata=t.get('samples',{}).get('data',[])
        times=[r[1] for r in sdata if isinstance(r,list) and len(r)>1 and isinstance(r[1],(int,float))]
        reg=t.get('registerTime'); unreg=t.get('unregisterTime')
        # IPC marker count in this thread
        st=t.get('stringTable',[])
        ipc=0
        for row in t.get('markers',{}).get('data',[]):
            if not isinstance(row,list): continue
            n=st[row[0]] if isinstance(row[0],int) and row[0]<len(st) else str(row[0])
            if 'InitializeFamily' in str(n): ipc+=1
        print('  t%d name=%-16s samples=%6d first=%8.1f last=%8.1f reg=%s unreg=%s IPCmarkers=%d'%(
            ti,name[:16],len(sdata), min(times) if times else -1, max(times) if times else -1, reg, unreg, ipc))

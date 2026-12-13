"""Analyze GHA cold-font profiles: download symbols via Mozilla API, count font IPC paths.
Usage: python analyze_gha_profiles.py <dir-of-profiles> <out.json>
"""
import json, os, sys, glob, urllib.request, time
D=sys.argv[1]; OUT=sys.argv[2]
proxy=urllib.request.ProxyHandler({'http':'http://127.0.0.1:7897','https':'http://127.0.0.1:7897'})
op=urllib.request.build_opener(proxy)
def symbolize(addrs,bid):
    out={}
    for i in range(0,len(addrs),200):
        chunk=addrs[i:i+200]
        body={"jobs":[{"memoryMap":[["xul.pdb",bid]],"stacks":[[[0,a] for a in chunk]]}]}
        req=urllib.request.Request('https://symbolication.services.mozilla.com/symbolicate/v5',
            data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
        for attempt in range(4):
            try:
                r=op.open(req,timeout=90)
                frames=json.loads(r.read())['results'][0]['stacks'][0]
                for a,f in zip(chunk,frames): out[a]=f.get('function','?') if isinstance(f,dict) else '?'
                break
            except Exception as e:
                time.sleep(2)
    return out
keys=['InitializeFamily','FindFontForChar','MakeTextRun','BuildTextRunsScanner',
      'nsTableWrapperFrame::Reflow','ContentRangeInserted','DetermineProximityToViewport',
      'ProcessReflowCommands','DoFlushPendingNotifications']
results=[]
for prof in sorted(glob.glob(os.path.join(D,'profile-*.json'))):
    d=json.load(open(prof,encoding='utf-8'))
    xul=None
    for p in d.get('processes',[]):
        for l in p.get('libs',[]):
            if l['name']=='xul.dll': xul=l; break
        if xul: break
    if not xul:
        results.append({'profile':os.path.basename(prof),'error':'no xul'}); continue
    bid=xul['breakpadId']; base=xul['start']
    # collect addresses in all threads
    syms={}; perproc={}
    for pi,p in enumerate(d['processes']):
        for ti,t in enumerate(p.get('threads',[])):
            stk=t.get('stackTable',{}).get('data',[]); ft=t.get('frameTable',{}).get('data',[])
            st=t.get('stringTable',[]); sdata=t.get('samples',{}).get('data',[])
            addrs=set()
            for row in sdata:
                if not isinstance(row,list) or len(row)<2 or row[0] is None: continue
                si=row[0]; dep=0
                while si is not None and dep<150:
                    e=stk[si]; fi=e[1] if isinstance(e,list) else e.get('frame')
                    if fi is not None and fi<len(ft) and isinstance(ft[fi],list):
                        loc=ft[fi][0]; s=st[loc] if isinstance(loc,int) and loc<len(st) else (loc if isinstance(loc,str) else '')
                        if isinstance(s,str) and s.startswith('0x'):
                            a=int(s,16)
                            if base<=a<base+0x30000000: addrs.add(a)
                    si=e[0] if isinstance(e,list) else e.get('prefix'); dep+=1
            if not addrs: continue
            rel={a:a-base for a in addrs}
            got=symbolize(list(rel.values()),bid)
            named={base+off:fn for off,fn in got.items()}
            cnt={k:0 for k in keys}; cpu=0
            for row in sdata:
                if not isinstance(row,list) or len(row)<2 or row[0] is None: continue
                if len(row)>4 and isinstance(row[4],(int,float)): cpu+=row[4]
                si=row[0]; dep=0; seen=set()
                while si is not None and dep<150:
                    e=stk[si]; fi=e[1] if isinstance(e,list) else e.get('frame')
                    if fi is not None and fi<len(ft) and isinstance(ft[fi],list):
                        loc=ft[fi][0]; s=st[loc] if isinstance(loc,int) and loc<len(st) else (loc if isinstance(loc,str) else '')
                        if isinstance(s,str) and s.startswith('0x'):
                            fn=named.get(int(s,16),'')
                            for k in keys:
                                if k in fn and k not in seen: cnt[k]+=1; seen.add(k)
                    si=e[0] if isinstance(e,list) else e.get('prefix'); dep+=1
            perproc['%d/%d'%(pi,ti)]={'hits':cnt,'cpu_ms':round(cpu/1e6,1)}
    results.append({'profile':os.path.basename(prof),'breakpad':bid,'threads':perproc})
    print(os.path.basename(prof), {k:sum(t['hits'][k] for t in perproc.values()) for k in keys}, flush=True)
json.dump(results,open(OUT,'w',encoding='utf-8'),indent=1)
print('saved',OUT,flush=True)

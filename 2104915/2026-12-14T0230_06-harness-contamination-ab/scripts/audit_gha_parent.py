import json, collections
P=r'S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\bug-2104915\gha-results\49125630223\font-cold-live\profile-cold_live_1.json'
d=json.load(open(P,encoding='utf-8'))
# GHA profile top-level threads = parent? find pid of process with IPC markers; inspect all threads for key strings
for label,threads in [('top',d.get('threads',[]))]+[('proc%d'%i,p['threads']) for i,p in enumerate(d['processes'])]:
    for ti,t in enumerate(threads):
        st=t.get('stringTable',[]); ft=t.get('frameTable',{}).get('data',[]); stk=t.get('stackTable',{}).get('data',[])
        cnt=collections.Counter(); n=0
        for row in t.get('samples',{}).get('data',[]):
            if not isinstance(row,list) or len(row)<2 or row[0] is None: continue
            n+=1; si=row[0]; dep=0; seen=set()
            while si is not None and dep<150:
                e=stk[si]; fi=e[1] if isinstance(e,list) else e.get('frame')
                if fi is not None and fi<len(ft) and isinstance(ft[fi],list):
                    loc=ft[fi][0]; s=st[loc] if isinstance(loc,int) and loc<len(st) else str(loc)
                    for k in ['AddFamilyToFontList','InitializeFamily','FindFontForChar','WebSocket','RemoteAgent','Statement::Execute','EnsureBookmarkRoots','GetDBConn','DirectWrite','ReadCMAP']:
                        if k in str(s): seen.add(k)
                si=e[0] if isinstance(e,list) else e.get('prefix'); dep+=1
            for k in seen: cnt[k]+=1
        if any(cnt.get(k,0)>0 for k in ['AddFamilyToFontList','InitializeFamily','FindFontForChar','WebSocket','Statement::Execute']):
            print(label,ti,'pid',t.get('pid'),'samples',n,dict(cnt))

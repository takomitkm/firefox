import json, os, glob, collections, sys
for pat in ['captures/A-bidi/profile-*.json','captures/B-nobidi/profile-*.json','captures/A-bidi/profile-*.json']:
  for p in sorted(glob.glob(pat)):
    if not os.path.exists(p) or os.path.getsize(p)<10000: continue
    d=json.load(open(p,encoding='utf-8'))
    # find all threads with InitializeFamily markers, pair them
    rows=[]
    for pi,proc in enumerate(d.get('processes',[])):
      for ti,t in enumerate(proc['threads']):
        st=t.get('stringTable',[])
        s=[];e=[]
        for r in t.get('markers',{}).get('data',[]):
          if not isinstance(r,list): continue
          n=st[r[0]] if isinstance(r[0],int) and r[0]<len(st) else str(r[0])
          if n!='PContent::Msg_InitializeFamily': continue
          ph=r[3] if len(r)>3 else None
          if ph==2:s.append(r[1])
          elif ph==3:e.append(r[2])
        durs=[ee-ss for ss,ee in zip(sorted(s),sorted(e)) if ee>=ss]
        if durs: rows.append((pi,ti,durs))
    # parent top-level samples classification (raw strings; no symbolization)
    top=d.get('threads',[])
    cls=collections.Counter(); cpu=0
    if top:
      t=top[0]; stk=t['stackTable']['data']; ft=t['frameTable']['data']; st=t['stringTable']
      for r in t.get('samples',{}).get('data',[]):
        if not isinstance(r,list) or len(r)<2 or r[0] is None: continue
        if len(r)>4 and isinstance(r[4],(int,float)): cpu+=r[4]
        si=r[0]; dep=0; seen=set()
        while si is not None and dep<120:
          en=stk[si]; fi=en[1] if isinstance(en,list) else en.get('frame')
          if fi is not None and fi<len(ft) and isinstance(ft[fi],list):
            loc=ft[fi][0]; s2=st[loc] if isinstance(loc,int) and loc<len(st) else str(loc)
            for k in ['InitializeFamily','ReadCMAP','Statement::Execute','WebSocket','RemoteAgent','AddFamilyToFontList']:
              if k in str(s2): seen.add(k)
          si=en[0] if isinstance(en,list) else en.get('prefix'); dep+=1
        for k in seen: cls[k]+=1
    def summary(rows):
      if not rows: return 'none'
      return '; '.join('proc%d/t%d n=%d total=%.1fms max=%.1fms'%(pi,ti,len(dr),sum(dr),max(dr)) for pi,ti,dr in rows)
    print('%-32s %s | parent_cpu=%.1fms parent_cls=%s'%(os.path.basename(p),summary(rows),cpu/1e6,dict(cls)),flush=True)

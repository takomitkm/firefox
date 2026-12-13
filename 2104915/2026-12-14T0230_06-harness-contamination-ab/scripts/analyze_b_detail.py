import json,glob,os,collections
for p in sorted(glob.glob('captures/B-nobidi/profile-B_r*.json')):
    d=json.load(open(p,encoding='utf-8'))
    # content process with IPC markers
    target=None
    for pi,proc in enumerate(d['processes']):
      for ti,t in enumerate(proc['threads']):
        st=t.get('stringTable',[])
        if any((st[r[0]] if isinstance(r[0],int) and r[0]<len(st) else str(r[0]))=='PContent::Msg_InitializeFamily' for r in t.get('markers',{}).get('data',[]) if isinstance(r,list)):
          target=(pi,ti); break
      if target: break
    pi,ti=target; t=d['processes'][pi]['threads'][ti]; st=t['stringTable']
    s=[];e=[]
    for r in t['markers']['data']:
      if not isinstance(r,list): continue
      n=st[r[0]] if isinstance(r[0],int) and r[0]<len(st) else str(r[0])
      if n!='PContent::Msg_InitializeFamily': continue
      ph=r[3] if len(r)>3 else None
      if ph==2:s.append(r[1])
      elif ph==3:e.append(r[2])
    pairs=[(ss,min([ee for ee in e if ee>=ss],default=None)) for ss in sorted(s)]
    pairs=[(ss,ee) for ss,ee in pairs if ee is not None]
    print(os.path.basename(p),'content proc',pi,ti,'IPC pairs',[(round(a,1),round(b,1),round(b-a,2)) for a,b in pairs])

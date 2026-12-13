import json, urllib.request, time
P=r'S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\profile-runr1.json'
OUT='analysis/parent-9229-sym.json'
proxy=urllib.request.ProxyHandler({'http':'http://127.0.0.1:7897','https':'http://127.0.0.1:7897'})
op=urllib.request.build_opener(proxy)
def sym(addrs,bid):
    out={}
    for i in range(0,len(addrs),150):
        ch=addrs[i:i+150]
        body={"jobs":[{"memoryMap":[["xul.pdb",bid]],"stacks":[[[0,a] for a in ch]]}]}
        req=urllib.request.Request('https://symbolication.services.mozilla.com/symbolicate/v5',
          data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
        for k in range(5):
            try:
                r=op.open(req,timeout=120)
                fr=json.loads(r.read())['results'][0]['stacks'][0]
                for a,f in zip(ch,fr): out[a]=f.get('function','?') if isinstance(f,dict) else '?'
                break
            except Exception: time.sleep(2)
    return out
d=json.load(open(P,encoding='utf-8'))
t=d['threads'][0]; base=[l for l in d['libs'] if l['name']=='xul.dll'][0]['start']; bid=[l for l in d['libs'] if l['name']=='xul.dll'][0]['breakpadId']
st=t['stringTable']; ft=t['frameTable']['data']; stk=t['stackTable']['data']; sdata=t['samples']['data']
addrs=set()
for row in sdata:
    if not isinstance(row,list) or len(row)<2: continue
    if not (5900<=row[1]<=6850): continue
    si=row[0]; dep=0
    while si is not None and dep<200:
        e=stk[si]; fi=e[1] if isinstance(e,list) else e.get('frame')
        if fi is not None and fi<len(ft) and isinstance(ft[fi],list):
            loc=ft[fi][0]; s=st[loc] if isinstance(loc,int) and loc<len(st) else (loc if isinstance(loc,str) else '')
            if isinstance(s,str) and s.startswith('0x'):
                a=int(s,16)
                if base<=a<base+0x30000000: addrs.add(a-base)
        si=e[0] if isinstance(e,list) else e.get('prefix'); dep+=1
print('symbolizing',len(addrs),flush=True)
S=sym(list(addrs),bid)
json.dump({hex(base+k):v for k,v in S.items()},open(OUT,'w',encoding='utf-8'),indent=1)
def nm(fi):
    f=ft[fi]; loc=f[0] if isinstance(f,list) else None
    s=st[loc] if isinstance(loc,int) and loc<len(st) else (loc if isinstance(loc,str) else '')
    if isinstance(s,str) and s.startswith('0x'):
        a=int(s,16); return S.get(a-base,s)
    return s
from collections import Counter
incl=Counter(); leaf=Counter(); n=0
for row in sdata:
    if not isinstance(row,list) or len(row)<2: continue
    if not (5914<=row[1]<=6837) or row[0] is None: continue
    n+=1; si=row[0]; ch=[]; dep=0
    while si is not None and dep<200:
        e=stk[si]; fi=e[1] if isinstance(e,list) else e.get('frame')
        if fi is not None: ch.append(nm(fi))
        si=e[0] if isinstance(e,list) else e.get('prefix'); dep+=1
    if ch: leaf[ch[0]]+=1
    for f in set(ch): incl[f]+=1
print('samples',n)
print('=== leaf ==='); [print('%5d %s'%(v,k[:110])) for k,v in leaf.most_common(15)]
print('=== inclusive top ==='); [print('%5d %s'%(v,k[:110])) for k,v in incl.most_common(35)]

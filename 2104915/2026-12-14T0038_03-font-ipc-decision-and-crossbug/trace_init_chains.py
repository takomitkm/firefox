"""Symbolize and dump full native call chains for InitializeFamily samples in a profile."""
import json, os, sys, urllib.request, time, collections
prof=sys.argv[1]; out=sys.argv[2]
proxy=urllib.request.ProxyHandler({'http':'http://127.0.0.1:7897','https':'http://127.0.0.1:7897'})
op=urllib.request.build_opener(proxy)
def sym(addrs,bid):
    res={}
    for i in range(0,len(addrs),150):
        ch=addrs[i:i+150]
        body={"jobs":[{"memoryMap":[["xul.pdb",bid]],"stacks":[[[0,a] for a in ch]]}]}
        req=urllib.request.Request('https://symbolication.services.mozilla.com/symbolicate/v5',
            data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
        for k in range(5):
            try:
                r=op.open(req,timeout=120)
                fr=json.loads(r.read())['results'][0]['stacks'][0]
                for a,f in zip(ch,fr): res[a]=f.get('function','?') if isinstance(f,dict) else '?'
                break
            except Exception as e: time.sleep(2)
    return res
d=json.load(open(prof,encoding='utf-8'))
# pick content process: thread with InitializeFamily address present
xul=None
for p in d['processes']:
    for l in p.get('libs',[]):
        if l['name']=='xul.dll': xul=l; break
    if xul: break
bid=xul['breakpadId']; base=xul['start']
target=None
for pi,p in enumerate(d['processes']):
    for ti,t in enumerate(p['threads']):
        st=t.get('stringTable',[])
        if any('InitializeFamily' in s for s in st):
            target=(pi,ti); break
    if target: break
pi,ti=target
t=d['processes'][pi]['threads'][ti]
stk=t['stackTable']['data']; ft=t['frameTable']['data']; st=t['stringTable']; sdata=t['samples']['data']
# gather all addresses
addrs=set()
for row in sdata:
    if not isinstance(row,list) or len(row)<2 or row[0] is None: continue
    si=row[0]; dep=0
    while si is not None and dep<200:
        e=stk[si]; fi=e[1] if isinstance(e,list) else e.get('frame')
        if fi is not None and fi<len(ft) and isinstance(ft[fi],list):
            loc=ft[fi][0]; s=st[loc] if isinstance(loc,int) and loc<len(st) else (loc if isinstance(loc,str) else '')
            if isinstance(s,str) and s.startswith('0x'):
                a=int(s,16)
                if base<=a<base+0x30000000: addrs.add(a-base)
        si=e[0] if isinstance(e,list) else e.get('prefix'); dep+=1
print('symbolizing',len(addrs),'addrs',flush=True)
S=sym(list(addrs),bid)
def name_at(a):
    if base<=a<base+0x30000000: return S.get(a-base,'?')
    return None
def frame_str(fi):
    f=ft[fi]; loc=f[0] if isinstance(f,list) else None
    s=st[loc] if isinstance(loc,int) and loc<len(st) else (loc if isinstance(loc,str) else '')
    if isinstance(s,str) and s.startswith('0x'):
        a=int(s,16); return name_at(a) or s
    return s
# classify chains containing InitializeFamily
patterns=['CommonFontFallback','GlobalFontFallback','FindSharedFamily','SearchAllFontsForChar',
          'InitializeFamily','FindFontForChar','GetFontListShmBlock','InitOtherFamilyNames',
          'FontFamily::','gfxFontGroup','nsTextFrame','BuildTextRunsScanner','SendInitializeFamily']
counts=collections.Counter(); examples={}; chains=[]; cpu_by_idx=collections.Counter()
for row in sdata:
    if not isinstance(row,list) or len(row)<2 or row[0] is None: continue
    si=row[0]; chain=[]; dep=0
    while si is not None and dep<200:
        e=stk[si]; fi=e[1] if isinstance(e,list) else e.get('frame')
        if fi is not None: chain.append(frame_str(fi))
        si=e[0] if isinstance(e,list) else e.get('prefix'); dep+=1
    if not any('InitializeFamily' in c for c in chain): continue
    key=[p for p in patterns[:3] if any(p in c for c in chain)]
    kind=key[0] if key else 'OTHER'
    counts[kind]+=1
    if kind not in examples:
        examples[kind]=chain
    chains.append({'time':row[1],'kind':kind,'cpu_ns':row[4] if len(row)>4 else None})
    # find family index from any frame with InitializeFamily signature context not possible from stack; mark unknown
json.dump({'profile':os.path.basename(prof),'breakpad':bid,'counts':dict(counts),
           'examples':examples,'sample_times':chains[:20]},open(out,'w',encoding='utf-8'),ensure_ascii=False,indent=1)
print('counts:',dict(counts),flush=True)
for kind,ch in examples.items():
    print('\n=== %s example chain (%d frames leaf->root) ==='%(kind,len(ch)))
    for i,c in enumerate(ch[:45]): print('%2d %s'%(i,c[:140]))

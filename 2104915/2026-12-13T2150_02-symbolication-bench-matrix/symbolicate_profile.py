"""Symbolicate all native frames in a profile window via Mozilla symbolication API v5.
Pure stdlib; uses proxy 127.0.0.1:7897. Caches results to JSON.
Usage: python symbolicate_profile.py <profile> <out.json> <proc> <t0> <t1> [pdbname]
"""
import urllib.request, json, sys, os, time
prof,out,pi,t0,t1=sys.argv[1],sys.argv[2],int(sys.argv[3]),float(sys.argv[4]),float(sys.argv[5])
d=json.load(open(prof,encoding='utf-8'))
p=d['processes'][pi]
xul=[l for l in p['libs'] if l['name']=='xul.dll'][0]
base=xul['start']; bid=xul['breakpadId']
t=p['threads'][0]
stk=t['stackTable']['data']; ft=t['frameTable']['data']; st=t['stringTable']
sdata=t['samples']['data']
# get distinct native addresses (frame table entries that are native, i.e. have 'location' as [stridx,...] with no url)
addr_set=set()
for row in sdata:
    if not isinstance(row,list) or len(row)<2: continue
    si,ts=row[0],row[1]
    if si is None or not (t0<=ts<=t1): continue
    dep=0
    while si is not None and dep<200:
        e=stk[si]
        fi=e[1] if isinstance(e,list) else e.get('frame')
        if fi is not None and isinstance(ft[fi],list):
            loc=ft[fi][0]
            locstr=st[loc] if isinstance(loc,int) and loc<len(st) else (loc if isinstance(loc,str) else '')
            if isinstance(locstr,str) and locstr.startswith('0x'):
                try:
                    a=int(locstr,16)
                    if base<=a<base+0x20000000: addr_set.add(a)
                except ValueError: pass
        si=e[0] if isinstance(e,list) else e.get('prefix'); dep+=1
print('native addrs to symbolize:',len(addr_set),flush=True)
addrs=sorted(addr_set)
# batch in chunks of 200
proxy=urllib.request.ProxyHandler({'http':'http://127.0.0.1:7897','https':'http://127.0.0.1:7897'})
op=urllib.request.build_opener(proxy)
sym={}
for i in range(0,len(addrs),200):
    chunk=addrs[i:i+200]
    body={"jobs":[{"memoryMap":[["xul.pdb",bid]],
                   "stacks":[[[0,a-base] for a in chunk]]}]}
    req=urllib.request.Request('https://symbolication.services.mozilla.com/symbolicate/v5',
        data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    for attempt in range(3):
        try:
            r=op.open(req,timeout=90)
            res=json.loads(r.read())
            frames=res['results'][0]['stacks'][0]
            for a,f in zip(chunk,frames):
                sym[a]=f.get('function','?') if isinstance(f,dict) else '?'
            break
        except Exception as e:
            print('batch',i,'attempt',attempt,'err',str(e)[:80],flush=True)
            time.sleep(2)
    else:
        print('FAILED batch',i,flush=True)
json.dump({hex(a):v for a,v in sym.items()},open(out,'w',encoding='utf-8'),indent=1)
print('saved',len(sym),'symbols to',out,flush=True)

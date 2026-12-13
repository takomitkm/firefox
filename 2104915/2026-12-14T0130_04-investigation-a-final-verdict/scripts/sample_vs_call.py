"""For a given profile + thread, count:
  - samples whose stack contains gfxPlatformFontList::InitializeFamily
  - actual PContent::Msg_InitializeFamily IPC markers (calls)
Requires a symbol map for the profile's xul breakpad id.
"""
import json, sys
from collections import Counter
def col_rows(c): return c['schema'], c['data'] if isinstance(c,dict) and 'data' in c else c
def main():
    path=sys.argv[1]
    prof=json.load(open(path,encoding='utf-8'))
    # find process with the most samples (the tab doing the work)
    best=None
    for pi,p in enumerate(prof['processes']):
        for ti,t in enumerate(p['threads']):
            sam=t.get('samples')
            if isinstance(sam,dict) and 'data' in sam:
                n=len(sam['data'])
                if best is None or n>best[3]: best=(pi,ti,t,n)
    pi,ti,t,n=best
    strings=t['stringTable']
    # stack frames containing 'InitializeFamily' (symbol names embedded in location string)
    ft=t['frameTable']; fs=ft['schema']; fdata=ft['data']
    stk=t['stackTable']; ss=stk['schema']; sdata=stk['data']
    sam=t['samples']; sams,samdata=col_rows(sam)
    ti_idx=sams.get('time',1); stack_idx=sams.get('stack',0)
    def loc(fi):
        if fi is None: return '?'
        li=fdata[fi][fs.get('location',0)]
        return strings[li] if isinstance(li,int) and 0<=li<len(strings) else str(li)
    def has_init(sidx):
        seen=set(); s=sidx
        while s is not None and s>=0 and s<len(sdata) and s not in seen:
            seen.add(s); r=sdata[s]; fi=r[ss.get('frame',1)]
            if 'InitializeFamily' in loc(fi): return True
            s=r[ss.get('prefix',0)]
        return False
    n_samples_init=0; init_times=[]
    for row in samdata:
        if not isinstance(row,list): continue
        tv=row[ti_idx] if ti_idx<len(row) else None
        if not isinstance(tv,(int,float)): continue
        si=row[stack_idx] if stack_idx<len(row) else None
        if has_init(si):
            n_samples_init+=1; init_times.append(tv)
    # marker call count
    mk=t['markers']; mks,mkdata=col_rows(mk)
    n_i=mks.get('name',0); s_i=mks.get('startTime',1); e_i=mks.get('endTime',2)
    starts=[]; ends=[]
    for row in mkdata:
        if not isinstance(row,list) or len(row)<=e_i: continue
        ni=row[n_i]; nm=strings[ni] if isinstance(ni,int) and 0<=ni<len(strings) else str(ni)
        if nm!='PContent::Msg_InitializeFamily': continue
        s=row[s_i]; e=row[e_i]
        if isinstance(s,(int,float)) and s>0: starts.append(s)
        if isinstance(e,(int,float)) and e>0: ends.append(e)
    starts.sort(); ends.sort(); ncalls=min(len(starts),len(ends))
    span=sum(ends[i]-starts[i] for i in range(ncalls)) if ncalls else 0
    print(f'{path.split("/")[-1]}: proc{pi}/t{ti} pid={t.get("pid")} samples_with_InitializeFamily_stack={n_samples_init}  actual_IPC_calls={ncalls}  total_span={span:.1f}ms')
    if init_times:
        print(f'   init sample times: first={min(init_times):.1f} last={max(init_times):.1f}')
if __name__=='__main__': main()

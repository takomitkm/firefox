"""Classify all samples in the window by deepest resolved symbol + IPC-wait presence."""
import json, sys
from collections import Counter
def col_rows(c): return c['schema'], c['data'] if isinstance(c,dict) and 'data' in c else c
def main():
    path,pi,ti,w0,w1=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]),float(sys.argv[4]),float(sys.argv[5])
    symfile=sys.argv[6] if len(sys.argv)>6 else None
    syms=json.load(open(symfile)) if symfile else {}
    prof=json.load(open(path,encoding='utf-8'))
    t=prof['processes'][pi]['threads'][ti]
    strings=t['stringTable']; ft=t['frameTable']; fs=ft['schema']; fdata=ft['data']
    stk=t['stackTable']; ss=stk['schema']; sdata=stk['data']
    sam=t['samples']; sams,samdata=col_rows(sam)
    ti_idx=sams.get('time',1); cpu_idx=sams.get('threadCPUDelta'); stack_idx=sams.get('stack',0)
    def loc(fi):
        if fi is None: return '?'
        li=fdata[fi][fs.get('location',0)]
        return strings[li] if isinstance(li,int) and 0<=li<len(strings) else str(li)
    def addr(fi):
        if fi is None: return None
        li=fdata[fi][fs.get('location',0)]
        l=strings[li] if isinstance(li,int) and 0<=li<len(strings) else str(li)
        return l.split()[0] if l.split() else l
    def dec(sidx):
        out=[]; seen=set(); s=sidx
        while s is not None and s>=0 and s<len(sdata) and s not in seen:
            seen.add(s); r=sdata[s]; fi=r[ss.get('frame',1)]
            out.append((fi,loc(fi), syms.get(addr(fi)) if addr(fi) else None)); s=r[ss.get('prefix',0)]
        return out
    deep=Counter(); ipc_present=Counter(); leaf_present=Counter()
    total=0; cpu_nonzero=0; cpu_sum=0
    IPC_KEYS=['Msg_InitializeFamily','ChannelSend','ZwWaitForAlertByThreadId','InitializeFamily','SendMessage','ChannelClose']
    for row in samdata:
        if not isinstance(row,list): continue
        tv=row[ti_idx] if ti_idx<len(row) else None
        if not isinstance(tv,(int,float)) or not (w0<=tv<=w1): continue
        total+=1
        cpu=row[cpu_idx] if cpu_idx is not None and cpu_idx<len(row) else 0
        if isinstance(cpu,(int,float)):
            cpu_sum+=cpu
            if cpu>0: cpu_nonzero+=1
        st=dec(row[stack_idx] if stack_idx<len(row) else None)
        # deepest resolved symbol
        deepest_resolved=None; deepest_resolved_depth=None
        for d,(fi,l,sy) in enumerate(st):
            if sy: deepest_resolved=sy; deepest_resolved_depth=d
        deep[deepest_resolved]+=1
        # IPC wait detection: is there a ZwWait / ChannelSend frame AND it's the deepest?
        any_ipc=[sy for (fi,l,sy) in st if sy and any(k in sy for k in IPC_KEYS)]
        # leaf raw frame (d0)
        leaf_raw=st[0][1] if st else '?'
        leaf_present[leaf_raw]+=1
        if any_ipc: ipc_present[any_ipc[-1]]+=1
    print(f'TOTAL={total} cpu_us_sum={cpu_sum:.0f} cpu_nonzero_samples={cpu_nonzero}')
    print('--- deepest resolved symbol per sample ---')
    for f,c in deep.most_common(30): print(f'  {c:6d}  {str(f)[:120]}')
    print('--- IPC-family frame present (deepest such frame) ---')
    for f,c in ipc_present.most_common(15): print(f'  {c:6d}  {str(f)[:120]}')
    print('--- raw leaf frame (d0) top 20 ---')
    for f,c in leaf_present.most_common(20): print(f'  {c:6d}  {str(f)[:120]}')
if __name__=='__main__': main()

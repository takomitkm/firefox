"""Dump decoded stacks for one proc/thread window, leaf-first, with symbol map."""
import json, sys
def col_rows(c):
    return c['schema'], c['data'] if isinstance(c, dict) and 'data' in c else c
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
    def sym(fi):
        a=addr(fi)
        return syms.get(a) if a else None
    def dec(sidx):
        out=[]; seen=set(); s=sidx
        while s is not None and s>=0 and s<len(sdata) and s not in seen:
            seen.add(s); r=sdata[s]; fi=r[ss.get('frame',1)]; out.append((fi,loc(fi),sym(fi))); s=r[ss.get('prefix',0)]
        return out
    shown=0
    cpu_sum=0
    for row in samdata:
        if not isinstance(row,list): continue
        tv=row[ti_idx] if ti_idx<len(row) else None
        if not isinstance(tv,(int,float)) or not (w0<=tv<=w1): continue
        cpu=row[cpu_idx] if cpu_idx is not None and cpu_idx<len(row) else 0
        cpu_sum+= cpu if isinstance(cpu,(int,float)) else 0
        si=row[stack_idx] if stack_idx<len(row) else None
        st=dec(si)
        if shown<3:
            print(f'--- sample t={tv} cpu_delta={cpu} depth={len(st)} leaf={st[0][1][:70] if st else "?"} ---')
            for depth,(fi,l,sy) in enumerate(st[:14]):
                print(f'   d{depth}: {l[:80]}   {"=> "+sy[:70] if sy else ""}')
            shown+=1
    print(f'TOTAL samples={sum(1 for r in samdata if isinstance(r,list) and isinstance(r[ti_idx] if ti_idx<len(r) else None,(int,float)) and w0<=r[ti_idx]<=w1)} cpu_us_sum={cpu_sum}')
if __name__=='__main__': main()

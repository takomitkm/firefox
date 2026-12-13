"""Count IPC markers in the window: distinguish samples from actual IPC messages."""
import json, sys
from collections import Counter, defaultdict
def col_rows(c): return c['schema'], c['data'] if isinstance(c,dict) and 'data' in c else c
def main():
    path,pi,ti=sys.argv[1],int(sys.argv[2]),int(sys.argv[3])
    w0=float(sys.argv[4]) if len(sys.argv)>4 else 0
    w1=float(sys.argv[5]) if len(sys.argv)>5 else 1e12
    prof=json.load(open(path,encoding='utf-8'))
    t=prof['processes'][pi]['threads'][ti]
    strings=t['stringTable']
    mk=t['markers']; mks,mkdata=col_rows(mk)
    # markers schema: name,startTime,endTime,phase,category,...
    n_idx=mks.get('name',0); s_idx=mks.get('startTime',1); e_idx=mks.get('endTime',2); ph_idx=mks.get('phase',3)
    print('marker schema:', mks)
    # find IPC markers
    cnt=Counter(); sample_by_name=defaultdict(int)
    names=Counter()
    total=0
    for row in mkdata:
        if not isinstance(row,list) or len(row)<=e_idx: continue
        ni=row[n_idx]
        nm=strings[ni] if isinstance(ni,int) and 0<=ni<len(strings) else str(ni)
        s=row[s_idx]; e=row[e_idx]
        if not isinstance(s,(int,float)): continue
        total+=1
        names[nm]+=1
        if any(k in nm for k in ['IPC','Send','Recv','InitializeFamily','ipc']):
            cnt[nm]+=1
    print('total markers:', total)
    print('--- IPC-ish marker names (all time) ---')
    for n,c in cnt.most_common(40): print(f'  {c:6d}  {n[:120]}')
    # Now focus on window: count markers whose start in window
    print(f'--- markers starting in [{w0},{w1}] (name contains InitializeFamily/Send/Recv) ---')
    win=defaultdict(int)
    for row in mkdata:
        if not isinstance(row,list) or len(row)<=e_idx: continue
        ni=row[n_idx]; nm=strings[ni] if isinstance(ni,int) and 0<=ni<len(strings) else str(ni)
        s=row[s_idx]
        if isinstance(s,(int,float)) and w0<=s<=w1:
            if any(k in nm for k in ['InitializeFamily','Send','Recv','IPC']):
                win[nm]+=1
    for n,c in win.most_common(40): print(f'  {c:6d}  {n[:120]}')
if __name__=='__main__': main()

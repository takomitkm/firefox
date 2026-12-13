"""Count actual Msg_InitializeFamily IPC markers (start+end pairs) in a profile.
Usage: python count_init_markers.py <profile.json>
Reports per-process thread: number of InitializeFamily markers, their total/blocking span,
and the sample count of InitializeFamily stack presence.
"""
import json, sys
from collections import Counter
def col_rows(c): return c['schema'], c['data'] if isinstance(c,dict) and 'data' in c else c
def main():
    path=sys.argv[1]
    prof=json.load(open(path,encoding='utf-8'))
    print(f'# {path.split("/")[-1]}  processes={len(prof["processes"])}')
    for pi,p in enumerate(prof['processes']):
        for ti,t in enumerate(p['threads']):
            strings=t['stringTable']; mk=t['markers']
            if not isinstance(mk,dict) or 'data' not in mk or not mk['data']: continue
            mks,mkdata=mk['schema'],mk['data']
            n_i=mks.get('name',0); s_i=mks.get('startTime',1); e_i=mks.get('endTime',2)
            starts=[]; ends=[]
            for row in mkdata:
                if not isinstance(row,list) or len(row)<=e_i: continue
                ni=row[n_i]; nm=strings[ni] if isinstance(ni,int) and 0<=ni<len(strings) else str(ni)
                if nm!='PContent::Msg_InitializeFamily': continue
                s=row[s_i]; e=row[e_i]
                if isinstance(s,(int,float)) and s>0: starts.append(s)
                if isinstance(e,(int,float)) and e>0: ends.append(e)
            # pair starts/ends
            starts.sort(); ends.sort()
            n=min(len(starts),len(ends))
            total_span=sum(ends[i]-starts[i] for i in range(n)) if n else 0
            print(f'  proc{pi}/t{ti} pid={t.get("pid")} type={t.get("processType")}: init_IPC_calls={n} total_block_span={total_span:.1f}ms max={max((ends[i]-starts[i] for i in range(n)),default=0):.1f}ms')
if __name__=='__main__': main()

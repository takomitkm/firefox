"""Measure DoFlushPendingNotifications / Reflow marker durations and wall span in a profile.
Usage: python reflow_dur.py <profile.json> [proc_hint]
"""
import json, sys
from collections import defaultdict
def col_rows(c): return c['schema'], c['data'] if isinstance(c,dict) and 'data' in c else c
def main():
    path=sys.argv[1]
    prof=json.load(open(path,encoding='utf-8'))
    print(f'# {path.split("/")[-1]}')
    for pi,p in enumerate(prof['processes']):
        for ti,t in enumerate(p['threads']):
            strings=t['stringTable']; mk=t['markers']
            if not isinstance(mk,dict) or 'data' not in mk or not mk['data']: continue
            mks,mkdata=mk['schema'],mk['data']
            n_i=mks.get('name',0); s_i=mks.get('startTime',1); e_i=mks.get('endTime',2)
            # find DoFlushPendingNotifications intervals (phase with start&end>0)
            durs=[]; start_times=[]
            for row in mkdata:
                if not isinstance(row,list): continue
                ni=row[n_i]; nm=strings[ni] if isinstance(ni,int) and 0<=ni<len(strings) else str(ni)
                if nm!='DoFlushPendingNotifications': continue
                s=row[s_i]; e=row[e_i]
                if isinstance(s,(int,float)) and isinstance(e,(int,float)) and e>s:
                    durs.append(e-s); start_times.append(s)
            if durs:
                durs.sort(reverse=True)
                print(f'  proc{pi}/t{ti} pid={t.get("pid")} DoFlush intervals={len(durs)} top5={[round(d,1) for d in durs[:5]]} total={sum(durs):.1f} first_start={min(start_times):.1f}')
if __name__=='__main__': main()

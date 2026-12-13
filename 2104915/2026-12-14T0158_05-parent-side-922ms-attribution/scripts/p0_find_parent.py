import json
P=r'S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\profile-runr1.json'
d=json.load(open(P,encoding='utf-8'))
# libs: top-level (parent) libs vs process libs
print('top libs count',len(d.get('libs',[])))
for pi,p in enumerate(d['processes']):
    libs=p.get('libs',[])
    # Look for browser-specific markers
    t=p['threads'][0]; st=t.get('stringTable',[])
    names=set()
    for row in t.get('markers',{}).get('data',[]):
        if not isinstance(row,list): continue
        n=st[row[0]] if isinstance(row[0],int) and row[0]<len(st) else str(row[0])
        names.add(n)
    browser_hits=[n for n in names if any(k in n for k in ['Browser','TabParent','ContentParent','InitAliased','gfxPlatform','RebuildFont','PContent::Msg_InitializeFamily','InitializeFamily'])]
    print('proc%d pid=%s libs=%d browser_hits=%s'%(
        pi,p.get('info',{}).get('pid') or t.get('pid'),len(libs), browser_hits[:10]))

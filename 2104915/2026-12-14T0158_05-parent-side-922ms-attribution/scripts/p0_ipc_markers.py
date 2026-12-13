import json
d=json.load(open(r'S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\profile-runr1.json',encoding='utf-8'))
for pi in (0,2,4):
    p=d['processes'][pi]; t=p['threads'][0]; st=t['stringTable']
    print('=== proc%d pid=%s IPC markers named InitializeFamily ==='%(pi,t.get('pid')))
    for row in t['markers']['data']:
        if not isinstance(row,list): continue
        n=st[row[0]] if isinstance(row[0],int) and row[0]<len(st) else str(row[0])
        if 'InitializeFamily' in n:
            print('  %.2f-%.2f phase=%s %s'%(row[1],row[2],row[3] if len(row)>3 else None,n[:70]))

import json, urllib.request, sys
proxy=urllib.request.ProxyHandler({'http':'http://127.0.0.1:7897','https':'http://127.0.0.1:7897'})
op=urllib.request.build_opener(proxy)
def get(url):
    req=urllib.request.Request(url, headers={'Accept':'application/json','User-Agent':'bug-triage/1.0'})
    with op.open(req, timeout=60) as r:
        return json.loads(r.read().decode('utf-8'))
for bid in ['2104915','2052450','1676966']:
    try:
        d=get('https://bugzilla.mozilla.org/rest/bug/%s?include_fields=id,summary,status,resolution,product,component,type,priority,severity,creation_time,last_change_time,cf_last_resolved,keywords,whiteboard,version,target_milestone,blocks,depends_on,see_also'%bid)
        json.dump(d, open('bugzilla/bug-%s.json'%bid,'w',encoding='utf-8'), ensure_ascii=False, indent=1)
        b=d['bugs'][0]
        print('%s | %s | %s/%s | %s | %s' % (b['id'], b['status'], b['product'], b['component'], b['summary'][:90], b.get('resolution','')))
    except Exception as e:
        print(bid,'ERR',type(e).__name__,str(e)[:200])

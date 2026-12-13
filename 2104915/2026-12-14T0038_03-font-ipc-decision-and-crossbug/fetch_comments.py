import json, urllib.request
proxy=urllib.request.ProxyHandler({'http':'http://127.0.0.1:7897','https':'http://127.0.0.1:7897'})
op=urllib.request.build_opener(proxy)
def get(url):
    req=urllib.request.Request(url, headers={'Accept':'application/json','User-Agent':'bug-triage/1.0'})
    with op.open(req, timeout=90) as r:
        return json.loads(r.read().decode('utf-8'))
for bid in ['2104915','2052450','1676966']:
    try:
        d=get('https://bugzilla.mozilla.org/rest/bug/%s/comment'%bid)
        json.dump(d, open('bugzilla/comments-%s.json'%bid,'w',encoding='utf-8'), ensure_ascii=False, indent=1)
        cs=d['bugs'][str(bid)]['comments']
        print('=== %s : %d comments ===' % (bid, len(cs)))
        for c in cs:
            print('--- #%s %s (%s) ---' % (c['count'], c['creator'], c['creation_time'][:10]))
            body=c['text'][:600].replace('\n',' ')
            print(body)
    except Exception as e:
        print(bid,'ERR',type(e).__name__,str(e)[:200])

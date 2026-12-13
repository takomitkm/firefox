"""Experiment A: original-style BiDi poll harness on local immutable live snapshot.
Reproduces run_capture.py's script.evaluate expression and 0.4s cadence. Records profiler.
"""
import json, os, socket, subprocess, sys, time, http.server, threading, functools
sys.path.insert(0, r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\scripts")
from bidi_client import BiDiClient
BASE=r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic"
SRV_DIR=os.path.join(BASE,'evidence-snapshot')
PAGE='live-contributors-2026-12-13.html'
FF=r"C:\Program Files\Mozilla Firefox\firefox.exe"
TMP=r"S:\apps\llm\agentwork\.tmp\fontipc-harness-control\captures\A-bidi"
MODE=sys.argv[1]; PORT=int(sys.argv[2])
PROFILE=os.path.join(TMP,'profile-'+MODE)
DUMP=os.path.join(TMP,'profile-%s.json'%MODE)
LOG=os.path.join(TMP,'poll-%s.json'%MODE)
SHOT=os.path.join(TMP,'shot-%s.png'%MODE)
if os.path.isdir(PROFILE): subprocess.run(['cmd','/c','rmdir','/s','/q',PROFILE],capture_output=True)
os.makedirs(PROFILE,exist_ok=True)
if os.path.exists(DUMP): os.remove(DUMP)
subprocess.run(["pwsh","-NoProfile","-Command",
  f"$c=Get-NetTCPConnection -LocalPort {PORT} -State Listen -EA SilentlyContinue; foreach($x in $c){{ Stop-Process -Id $x.OwningProcess -Force -EA SilentlyContinue }}"],capture_output=True)
time.sleep(1)
env=dict(os.environ)
env.update(MOZ_PROFILER_STARTUP='1',MOZ_PROFILER_STARTUP_ENTRIES='30000000',MOZ_PROFILER_STARTUP_INTERVAL='1',
           MOZ_PROFILER_STARTUP_FEATURES='cpu,js,leaf,stackwalk,responsiveness,ipcmessages,processcpu,seqstyle',
           MOZ_PROFILER_SHUTDOWN=DUMP)
proc=subprocess.Popen([FF,'--profile',PROFILE,'--remote-debugging-port',str(PORT),
  '--new-instance','--no-first-run','--no-default-browser-check','--disable-notifications','--lang','en-US','about:blank'],
  env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
up=False
for _ in range(80):
    try:
        s=socket.create_connection(("127.0.0.1",PORT),timeout=1); s.close(); up=True; break
    except OSError: time.sleep(0.5)
if not up: print('NO PORT',flush=True); sys.exit(1)
c=BiDiClient(PORT,timeout=90)
c.send('session.new',{'capabilities':{'alwaysMatch':{'acceptInsecureCerts':True}}},timeout=60)
tree=None
for _ in range(10):
    try:
        tree=c.send('browsingContext.getTree',{},timeout=60)
        if tree.get('contexts'): break
    except Exception: time.sleep(2)
ctx=next((i['context'] for i in tree['contexts'] if i.get('parent') is None),tree['contexts'][0]['context'])
handler=functools.partial(http.server.SimpleHTTPRequestHandler,directory=SRV_DIR)
srv=http.server.ThreadingHTTPServer(('127.0.0.1',PORT+100),handler)
threading.Thread(target=srv.serve_forever,daemon=True).start()
nav_start=time.time()
c.send('browsingContext.navigate',{'context':ctx,'url':f'http://127.0.0.1:{PORT+100}/{PAGE}','wait':'none'},timeout=60)
EXPR=("JSON.stringify({rs:document.readyState,title:document.title,href:location.href,now:performance.now(),"
 "nav:(function(){var n=performance.getEntriesByType('navigation')[0];return n?{ds:n.domContentLoadedEventStart,dc:n.domContentLoadedEventEnd,ls:n.loadEventStart,le:n.loadEventEnd,rs:n.responseStart}:null})(),"
 "paint:performance.getEntriesByType('paint').map(function(p){return {n:p.name,t:p.startTime};}),"
 "rows:document.querySelectorAll('#wall .cw tbody tr').length,parts:document.querySelectorAll('#wall .cw-part').length,"
 "cw:document.querySelectorAll('#wall .cw').length,details:document.querySelectorAll('#wall details').length,"
 "imgs:document.querySelectorAll('#wall img').length,descendants:document.querySelectorAll('#wall *').length,"
 "cv:getComputedStyle(document.querySelector('.cw-part')||document.body).contentVisibility,"
 "cis:(function(){var e=document.querySelector('.cw-part');return e?getComputedStyle(e).containIntrinsicSize:null})(),"
 "wallrect:(function(){var e=document.getElementById('wall');return e?{w:e.getBoundingClientRect().width,h:e.getBoundingClientRect().height}:null})()})")
records=[]
t0=time.time()
while time.time()-t0<20:
    st=time.time()
    try:
        r=c.send('script.evaluate',{'expression':EXPR,'target':{'context':ctx},'awaitPromise':False,'resultOwnership':'root'},timeout=30)
        val=r.get('result',{}).get('value')
        d=json.loads(val) if isinstance(val,str) else {}
    except Exception as e:
        d={'err':str(e)[:100]}
    records.append({'wall':round(time.time()-nav_start,4),'duration':round(time.time()-st,4),**d})
    if d.get('rs')=='complete' and time.time()-nav_start>7: break
    time.sleep(0.4)
json.dump({'mode':MODE,'nav_start_epoch':nav_start,'records':records},open(LOG,'w',encoding='utf-8'),indent=1)
# let settle, end cleanly
time.sleep(3)
try: c.send('session.end',{},timeout=90)
except Exception: pass
c.close()
# graceful close so profiler writes; do not kill until dump exists
for _ in range(20):
    subprocess.run(["powershell.exe","-NoProfile","-Command",f"$p=Get-Process -Id {proc.pid} -ErrorAction SilentlyContinue; if($p){{$p.CloseMainWindow()|Out-Null}}"],capture_output=True)
    if os.path.exists(DUMP) and os.path.getsize(DUMP)>10000: break
    time.sleep(3)
for _ in range(120):
    if os.path.exists(DUMP) and os.path.getsize(DUMP)>10000:
        s1=os.path.getsize(DUMP); time.sleep(2); s2=os.path.getsize(DUMP)
        if s1==s2: break
    time.sleep(1)
srv.shutdown()
print(json.dumps({'mode':MODE,'dump':os.path.exists(DUMP),'size':os.path.getsize(DUMP) if os.path.exists(DUMP) else 0,'polls':len(records)}),flush=True)

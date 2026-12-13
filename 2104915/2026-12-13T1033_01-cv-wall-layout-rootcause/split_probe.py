import json, os, socket, subprocess, sys, time, http.server, threading, functools
sys.path.insert(0, r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\scripts")
from bidi_client import BiDiClient
RUN=sys.argv[1]; SRV_DIR=sys.argv[2]; PAGE=sys.argv[3]; PORT=int(sys.argv[4])
FF=r"C:\Program Files\Mozilla Firefox\firefox.exe"
TMP=r"S:\apps\llm\agentwork\.tmp\fxwall-2104915"
PROFILE=os.path.join(TMP,"profile-split-"+RUN)
if os.path.isdir(PROFILE): subprocess.run(["cmd","/c","rmdir","/s","/q",PROFILE],capture_output=True)
os.makedirs(PROFILE,exist_ok=True)
subprocess.run(["pwsh","-NoProfile","-Command",
  f"$c=Get-NetTCPConnection -LocalPort {PORT} -State Listen -EA SilentlyContinue; foreach($x in $c){{ Stop-Process -Id $x.OwningProcess -Force -EA SilentlyContinue }}"],capture_output=True)
time.sleep(1)
proc=subprocess.Popen([FF,"--profile",PROFILE,"--remote-debugging-port",str(PORT),"--new-instance",
  "--no-first-run","--no-default-browser-check","--disable-notifications","--lang","en-US","about:blank"],
  stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
up=False
for _ in range(80):
    try:
        s=socket.create_connection(("127.0.0.1",PORT),timeout=1); s.close(); up=True; break
    except OSError: time.sleep(0.5)
print("up",up,flush=True)
c=BiDiClient(PORT,timeout=120)
c.send("session.new",{"capabilities":{"alwaysMatch":{"acceptInsecureCerts":True}}},timeout=60)
ctx=None
for _ in range(30):
    try:
        tr=c.send("browsingContext.getTree",{},timeout=6)
        if tr.get("contexts"): ctx=tr["contexts"][0]["context"]; break
    except Exception: pass
    time.sleep(1)
if not ctx:
    try:
        cr=c.send("browsingContext.create",{"type":"tab"},timeout=15); ctx=cr.get("context")
    except Exception: pass
print("ctx",ctx,flush=True)
if not ctx: print("NO CONTEXT"); sys.exit(2)
preload=("window.__lt=[];window.__marks=[];"
 "try{new PerformanceObserver(function(l){for(const e of l.getEntries())window.__lt.push({s:Math.round(e.startTime),d:Math.round(e.duration)})}).observe({entryTypes:['longtask']})}catch(e){}"
 "document.addEventListener('DOMContentLoaded',function(){window.__marks.push(['DCL',Math.round(performance.now())])},true);"
 "window.addEventListener('load',function(){window.__marks.push(['load',Math.round(performance.now())])},true);")
c.send("script.addPreloadScript",{"functionDeclaration":"() => { %s }"%preload,"contexts":[ctx]},timeout=30)
handler=functools.partial(http.server.SimpleHTTPRequestHandler,directory=SRV_DIR)
srv=http.server.ThreadingHTTPServer(("127.0.0.1",PORT+100),handler)
threading.Thread(target=srv.serve_forever,daemon=True).start()
c.send("browsingContext.navigate",{"context":ctx,"url":f"http://127.0.0.1:{PORT+100}/{PAGE}","wait":"none"},timeout=60)
t0=time.time()
while time.time()-t0<150:
    try:
        r=c.send("script.evaluate",{"expression":"JSON.stringify({u:location.href,rs:document.readyState})","target":{"context":ctx},"awaitPromise":False,"resultOwnership":"root"},timeout=30)
        d=json.loads(r.get("result",{}).get("value") or "{}")
        if "127.0.0.1" in d.get("u","") and d.get("rs")=="complete": break
    except Exception: pass
    time.sleep(0.3)
time.sleep(3)
PROBE=("JSON.stringify((function(){var n=performance.getEntriesByType('navigation')[0];"
 "return {nav:n?{resp:Math.round(n.responseStart),dcl:Math.round(n.domContentLoadedEventStart),load:Math.round(n.loadEventStart)}:null,"
 "lt:window.__lt||[],marks:window.__marks||[],"
 "parts:document.querySelectorAll('.cw-part').length,rows:document.querySelectorAll('tbody tr').length,"
 "details:document.querySelectorAll('details').length,imgs:document.querySelectorAll('img').length,"
 "desc:document.querySelectorAll('*').length};})())")
r=c.send("script.evaluate",{"expression":PROBE,"target":{"context":ctx},"awaitPromise":False,"resultOwnership":"root"},timeout=30)
val=r.get("result",{}).get("value")
d=json.loads(val) if isinstance(val,str) else {"raw":val}
print("RESULT",json.dumps(d),flush=True)
with open(os.path.join(r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\bug-2104915\bench-results","bench-split-%s.json"%RUN),"w",encoding="utf-8") as f:
    json.dump({"run":RUN,"dir":SRV_DIR,"page":PAGE,"data":d},f,indent=1)
try: c.send("session.end",{},timeout=60)
except Exception: pass
c.close()
subprocess.run(["pwsh","-NoProfile","-Command",
  "Get-CimInstance Win32_Process -Filter \"Name='firefox.exe'\" | Where-Object { $_.CommandLine -match 'profile-split-' } | ForEach-Object { taskkill /PID $_.ProcessId /T /F 2>&1 | Out-Null }"],capture_output=True)
print("DONE",flush=True)

import json, os, socket, subprocess, sys, time, http.server, threading, functools
sys.path.insert(0, r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\scripts")
from bidi_client import BiDiClient
FF = r"C:\Program Files\Mozilla Firefox\firefox.exe"
TMP = r"S:\apps\llm\agentwork\.tmp\fxwall-2104915"
PROFILE = os.path.join(TMP, "profile-live")
port = 9331
SRV_DIR = r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\evidence-snapshot"
RUN = sys.argv[1] if len(sys.argv) > 1 else "live"
PAGE = sys.argv[2] if len(sys.argv) > 2 else "live-contributors-2026-12-13.html"
if os.path.isdir(PROFILE):
    subprocess.run(["cmd","/c","rmdir","/s","/q",PROFILE],capture_output=True)
os.makedirs(PROFILE, exist_ok=True)
subprocess.run(["pwsh","-NoProfile","-Command",
  f"$c=Get-NetTCPConnection -LocalPort {port} -State Listen -EA SilentlyContinue; foreach($x in $c){{ Stop-Process -Id $x.OwningProcess -Force -EA SilentlyContinue }}"],capture_output=True)
time.sleep(1)
proc = subprocess.Popen([FF,"--profile",PROFILE,"--remote-debugging-port",str(port),
  "--new-instance","--no-first-run","--no-default-browser-check","--disable-notifications",
  "--lang","en-US","about:blank"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
print("pid", proc.pid, flush=True)
up=False
for _ in range(80):
    try:
        s=socket.create_connection(("127.0.0.1",port),timeout=1); s.close(); up=True; break
    except OSError: time.sleep(0.5)
print("up", up, flush=True)
c=BiDiClient(port,timeout=120)
c.send("session.new",{"capabilities":{"alwaysMatch":{"acceptInsecureCerts":True}}},timeout=60)
tree=None
for _ in range(10):
    try:
        tree=c.send("browsingContext.getTree",{},timeout=60)
        if tree.get("contexts"): break
    except Exception as e: print("retry",str(e)[:60],flush=True)
    time.sleep(2)
ctx=tree["contexts"][0]["context"]
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SRV_DIR)
srv=http.server.ThreadingHTTPServer(("127.0.0.1",port+100),handler)
threading.Thread(target=srv.serve_forever,daemon=True).start()
url=f"http://127.0.0.1:{port+100}/{PAGE}"
print("navigating", url, flush=True)
nav=c.send("browsingContext.navigate",{"context":ctx,"url":url,"wait":"none"},timeout=60)
print("NAV", nav.get("navigation"), flush=True)
# preload longtask collector
c.send("script.evaluate",{"expression":"window.__longtasks=[];(function(){try{new PerformanceObserver(function(l){for(const e of l.getEntries())window.__longtasks.push(e.duration)}).observe({entryTypes:['longtask']})}catch(e){}})()","target":{"context":ctx},"awaitPromise":False,"resultOwnership":"root"},timeout=30)
t0=time.time(); last=None
while time.time()-t0 < 90:
    try:
        r=c.send("script.evaluate",{"expression":"JSON.stringify({u:location.href,rs:document.readyState})","target":{"context":ctx},"awaitPromise":False,"resultOwnership":"root"},timeout=30)
        d=json.loads(r.get("result",{}).get("value") or "{}")
        on="127.0.0.1" in d.get("u","")
        st=(on,d.get("rs"))
        if st!=last: print("  state ->",st,flush=True); last=st
        if on and d.get("rs")=="complete": break
    except Exception as e: print("poll",str(e)[:60],flush=True)
    time.sleep(0.3)
time.sleep(2)
PROBE=("JSON.stringify((function(){var n=performance.getEntriesByType('navigation')[0];"
 "return {rs:document.readyState,nav:n?{resp:n.responseStart,dcl:n.domContentLoadedEventStart,"
 "dcle:n.domContentLoadedEventEnd,load:n.loadEventStart,le:n.loadEventEnd}:null,"
 "paint:performance.getEntriesByType('paint').map(function(p){return {n:p.name,t:p.startTime};}),"
 "parts:document.querySelectorAll('.cw-part').length,"
 "rows:document.querySelectorAll('tbody tr').length,"
 "longtasks:window.__longtasks||null};})())")
r=c.send("script.evaluate",{"expression":PROBE,"target":{"context":ctx},"awaitPromise":False,"resultOwnership":"root"},timeout=30)
val=r.get("result",{}).get("value")
d=json.loads(val) if isinstance(val,str) else {"raw":val}
print("RESULT", json.dumps(d)[:700], flush=True)
with open(os.path.join(r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\bug-2104915\bench-results","bench-%s.json"%RUN),"w",encoding="utf-8") as f:
    json.dump({"run":RUN,"url":url,"page":PAGE,"data":d},f,indent=1)
try: c.send("session.end",{},timeout=60)
except Exception: pass
c.close()
subprocess.run(["pwsh","-NoProfile","-Command",
  "Get-CimInstance Win32_Process -Filter \"Name='firefox.exe'\" | Where-Object { $_.CommandLine -match 'profile-live' } | ForEach-Object { taskkill /PID $_.ProcessId /T /F 2>&1 | Out-Null }"],capture_output=True)
print("DONE", flush=True)

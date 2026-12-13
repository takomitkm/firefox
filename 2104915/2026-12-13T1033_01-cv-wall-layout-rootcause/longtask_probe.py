import json, os, socket, subprocess, sys, time, http.server, threading, functools
sys.path.insert(0, r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\scripts")
from bidi_client import BiDiClient
RUN = sys.argv[1]
SRV_DIR = sys.argv[2]
PAGE = sys.argv[3] if len(sys.argv) > 3 else "index.html"
PORT = int(sys.argv[4]) if len(sys.argv) > 4 else 9361
FF = r"C:\Program Files\Mozilla Firefox\firefox.exe"
TMP = r"S:\apps\llm\agentwork\.tmp\fxwall-2104915"
PROFILE = os.path.join(TMP, "profile-%s"%RUN)
if os.path.isdir(PROFILE):
    subprocess.run(["cmd","/c","rmdir","/s","/q",PROFILE],capture_output=True)
os.makedirs(PROFILE, exist_ok=True)
subprocess.run(["pwsh","-NoProfile","-Command",
  f"$c=Get-NetTCPConnection -LocalPort {PORT} -State Listen -EA SilentlyContinue; foreach($x in $c){{ Stop-Process -Id $x.OwningProcess -Force -EA SilentlyContinue }}"],capture_output=True)
time.sleep(1)
proc = subprocess.Popen([FF,"--profile",PROFILE,"--remote-debugging-port",str(PORT),
  "--new-instance","--no-first-run","--no-default-browser-check","--disable-notifications",
  "--lang","en-US","about:blank"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
print("pid",proc.pid,flush=True)
up=False
for _ in range(80):
    try:
        s=socket.create_connection(("127.0.0.1",PORT),timeout=1); s.close(); up=True; break
    except OSError: time.sleep(0.5)
print("up",up,flush=True)
c=BiDiClient(PORT,timeout=120)
c.send("session.new",{"capabilities":{"alwaysMatch":{"acceptInsecureCerts":True}}},timeout=60)
tree=None
for _ in range(10):
    try:
        tree=c.send("browsingContext.getTree",{},timeout=60)
        if tree.get("contexts"): break
    except Exception as e: print("retry",str(e)[:50],flush=True)
    time.sleep(2)
ctx=tree["contexts"][0]["context"]
# install preload: longtask observer + timestamps
preload = """
window.__lt=[];
try{new PerformanceObserver(function(l){for(const e of l.getEntries()){
  window.__lt.push({s:Math.round(e.startTime),d:Math.round(e.duration),n:e.name});
}}).observe({entryTypes:['longtask']});}catch(e){}
window.__marks=[];
function M(n){try{window.__marks.push({n:n,t:Math.round(performance.now())})}catch(e){}}
document.addEventListener('DOMContentLoaded',function(){M('DCL')},true);
window.addEventListener('load',function(){M('load')},true);
"""
try:
    c.send("script.addPreloadScript",{"functionDeclaration":"() => { %s }"%preload,"contexts":[ctx]},timeout=30)
    print("preload installed",flush=True)
except Exception as e:
    print("preload err",str(e)[:100],flush=True)
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SRV_DIR)
srv=http.server.ThreadingHTTPServer(("127.0.0.1",PORT+100),handler)
threading.Thread(target=srv.serve_forever,daemon=True).start()
url=f"http://127.0.0.1:{PORT+100}/{PAGE}"
c.send("browsingContext.navigate",{"context":ctx,"url":url,"wait":"none"},timeout=60)
t0=time.time(); last=None
while time.time()-t0 < 120:
    try:
        r=c.send("script.evaluate",{"expression":"JSON.stringify({u:location.href,rs:document.readyState})","target":{"context":ctx},"awaitPromise":False,"resultOwnership":"root"},timeout=30)
        d=json.loads(r.get("result",{}).get("value") or "{}")
        on="127.0.0.1" in d.get("u",""); st=(on,d.get("rs"))
        if st!=last: print("  state ->",st,flush=True); last=st
        if on and d.get("rs")=="complete": break
    except Exception as e: print("poll",str(e)[:50],flush=True)
    time.sleep(0.3)
time.sleep(3)
PROBE="JSON.stringify({lt:window.__lt||[],marks:window.__marks||[],nav:(function(){var n=performance.getEntriesByType('navigation')[0];return n?{dcl:Math.round(n.domContentLoadedEventStart),load:Math.round(n.loadEventStart),resp:Math.round(n.responseStart)}:null})(),parts:document.querySelectorAll('.cw-part').length})"
r=c.send("script.evaluate",{"expression":PROBE,"target":{"context":ctx},"awaitPromise":False,"resultOwnership":"root"},timeout=30)
val=r.get("result",{}).get("value")
d=json.loads(val) if isinstance(val,str) else {"raw":val}
print("RESULT",json.dumps(d),flush=True)
with open(os.path.join(r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\bug-2104915\bench-results","bench-%s.json"%RUN),"w",encoding="utf-8") as f:
    json.dump({"run":RUN,"dir":SRV_DIR,"data":d},f,indent=1)
try: c.send("session.end",{},timeout=60)
except Exception: pass
c.close()
subprocess.run(["pwsh","-NoProfile","-Command",
  "Get-CimInstance Win32_Process -Filter \"Name='firefox.exe'\" | Where-Object { $_.CommandLine -match 'profile-%s' } | ForEach-Object { taskkill /PID $_.ProcessId /T /F 2>&1 | Out-Null }"%RUN],capture_output=True)
print("DONE",flush=True)

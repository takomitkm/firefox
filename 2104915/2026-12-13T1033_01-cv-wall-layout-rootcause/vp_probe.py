import json, os, socket, subprocess, sys, time, http.server, threading, functools
sys.path.insert(0, r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\scripts")
from bidi_client import BiDiClient
FF = r"C:\Program Files\Mozilla Firefox\firefox.exe"
TMP = r"S:\apps\llm\agentwork\.tmp\fxwall-2104915"
PROFILE = os.path.join(TMP, "profile-vp2")
port = 9321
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
handler=functools.partial(http.server.SimpleHTTPRequestHandler,directory=os.getcwd())
srv=http.server.ThreadingHTTPServer(("127.0.0.1",port+100),handler)
threading.Thread(target=srv.serve_forever,daemon=True).start()
c.send("browsingContext.navigate",{"context":ctx,"url":f"http://127.0.0.1:{port+100}/bench_100rows.html","wait":"none"},timeout=60)
time.sleep(3)
r=c.send("script.evaluate",{"expression":"JSON.stringify({iw:window.innerWidth,ih:window.innerHeight,sw:screen.width,sh:screen.height,dpr:window.devicePixelRatio})","target":{"context":ctx},"awaitPromise":False,"resultOwnership":"root"},timeout=30)
print("VIEWPORT:", r.get("result",{}).get("value"), flush=True)
r2=c.send("script.evaluate",{"expression":"JSON.stringify((function(){window.scrollTo(0,document.body.scrollHeight);var p=document.querySelectorAll('.part');var laid=0;for(var i=0;i<p.length;i++){if(p[i].getBoundingClientRect().height>0)laid++;}return {parts:p.length,laid:laid,scrollH:document.body.scrollHeight};})())","target":{"context":ctx},"awaitPromise":False,"resultOwnership":"root"},timeout=30)
print("SCROLL:", r2.get("result",{}).get("value"), flush=True)
try: c.send("session.end",{},timeout=60)
except Exception: pass
c.close()
subprocess.run(["pwsh","-NoProfile","-Command",
  "Get-CimInstance Win32_Process -Filter \"Name='firefox.exe'\" | Where-Object { $_.CommandLine -match 'profile-vp2' } | ForEach-Object { taskkill /PID $_.ProcessId /T /F 2>&1 | Out-Null }"],capture_output=True)
print("DONE", flush=True)

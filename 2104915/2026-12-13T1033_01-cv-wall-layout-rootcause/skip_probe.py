import json, os, socket, subprocess, sys, time, http.server, threading, functools
sys.path.insert(0, r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\scripts")
from bidi_client import BiDiClient
FF = r"C:\Program Files\Mozilla Firefox\firefox.exe"
TMP = r"S:\apps\llm\agentwork\.tmp\fxwall-2104915"
PROFILE = os.path.join(TMP, "profile-skip")
port = 9325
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
handler=functools.partial(http.server.SimpleHTTPRequestHandler,directory=os.path.dirname(r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\bugzilla-drafts\repro.html"))
srv=http.server.ThreadingHTTPServer(("127.0.0.1",port+100),handler)
threading.Thread(target=srv.serve_forever,daemon=True).start()
# serve repro.html from its dir
srv_dir = os.path.dirname(r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\bugzilla-drafts\repro.html")
handler2 = functools.partial(http.server.SimpleHTTPRequestHandler, directory=srv_dir)
srv2 = http.server.ThreadingHTTPServer(("127.0.0.1",port+101),handler2)
threading.Thread(target=srv2.serve_forever,daemon=True).start()
c.send("browsingContext.navigate",{"context":ctx,"url":f"http://127.0.0.1:{port+101}/repro.html","wait":"none"},timeout=60)
time.sleep(4)
# probe all .cw-part: offsetHeight, getBoundingClientRect, and whether table inside has real rows
expr = """JSON.stringify((function(){
  var parts=document.querySelectorAll('.cw-part');
  var out=[];
  for(var i=0;i<parts.length;i++){
    var p=parts[i]; var t=p.querySelector('table');
    var r=p.getBoundingClientRect();
    // check how many rows are actually laid out (have offsetParent or height)
    var rows=t?t.querySelectorAll('tbody tr').length:0;
    var laidRows=0;
    if(t){var trs=t.querySelectorAll('tbody tr');for(var j=0;j<trs.length;j++){if(trs[j].getBoundingClientRect().height>0)laidRows++;}}
    out.push({i:i,top:Math.round(r.top),h:Math.round(r.height),intrinsic:p.style.getPropertyValue('--h'),rows:rows,laidRows:laidRows});
  }
  return {parts:out.length,first:out.slice(0,3),last:out.slice(-2),mid:out[Math.floor(out.length/2)]};
})())"""
r=c.send("script.evaluate",{"expression":expr,"target":{"context":ctx},"awaitPromise":False,"resultOwnership":"root"},timeout=30)
print("PROBE:", json.dumps(r.get("result",{}).get("value"))[:2500], flush=True)
try: c.send("session.end",{},timeout=60)
except Exception: pass
c.close()
subprocess.run(["pwsh","-NoProfile","-Command",
  "Get-CimInstance Win32_Process -Filter \"Name='firefox.exe'\" | Where-Object { $_.CommandLine -match 'profile-skip' } | ForEach-Object { taskkill /PID $_.ProcessId /T /F 2>&1 | Out-Null }"],capture_output=True)
print("DONE", flush=True)

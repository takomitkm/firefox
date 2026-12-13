import json, os, socket, subprocess, sys, time, http.server, threading, functools
sys.path.insert(0, r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\scripts")
from bidi_client import BiDiClient
RUN = sys.argv[1]
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 9341
FF = r"C:\Program Files\Mozilla Firefox\firefox.exe"
BASE = r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic"
TMP = r"S:\apps\llm\agentwork\.tmp\fxwall-2104915"
PROFILE = os.path.join(TMP, "profile-%s" % RUN)
DUMP = os.path.join(BASE, "profile-run%s.json" % RUN)
SRV_DIR = r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\evidence-snapshot"
if os.path.isdir(PROFILE):
    subprocess.run(["cmd","/c","rmdir","/s","/q",PROFILE],capture_output=True)
os.makedirs(PROFILE, exist_ok=True)
env = dict(os.environ)
env["MOZ_PROFILER_STARTUP"] = "1"
env["MOZ_PROFILER_STARTUP_ENTRIES"] = "50000000"
env["MOZ_PROFILER_STARTUP_INTERVAL"] = "1"
env["MOZ_PROFILER_STARTUP_FEATURES"] = "cpu,js,leaf,stackwalk,responsiveness,ipcmessages,processcpu,screenshots,seqstyle"
env["MOZ_PROFILER_SHUTDOWN"] = DUMP
subprocess.run(["pwsh","-NoProfile","-Command",
  f"$c=Get-NetTCPConnection -LocalPort {PORT} -State Listen -EA SilentlyContinue; foreach($x in $c){{ Stop-Process -Id $x.OwningProcess -Force -EA SilentlyContinue }}"],capture_output=True)
time.sleep(2)
proc = subprocess.Popen([FF,"--profile",PROFILE,"--remote-debugging-port",str(PORT),
  "--new-instance","--no-first-run","--no-default-browser-check","--disable-notifications",
  "--lang","en-US","about:blank"],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
print("LAUNCHED pid=%d run=%s"%(proc.pid,RUN),flush=True)
up=False
for _ in range(80):
    try:
        s=socket.create_connection(("127.0.0.1",PORT),timeout=1); s.close(); up=True; break
    except OSError: time.sleep(0.5)
if not up: print("PORT NEVER CAME UP"); sys.exit(1)
print("PORT UP",flush=True)
c=BiDiClient(PORT,timeout=120)
c.send("session.new",{"capabilities":{"alwaysMatch":{"acceptInsecureCerts":True}}},timeout=60)
tree=None
for _ in range(10):
    try:
        tree=c.send("browsingContext.getTree",{},timeout=60)
        if tree.get("contexts"): break
    except Exception as e: print("retry",str(e)[:60],flush=True)
    time.sleep(2)
ctx=None
for item in tree["contexts"]:
    if item.get("parent") is None: ctx=item["context"]; break
ctx=ctx or tree["contexts"][0]["context"]
print("CTX",ctx,flush=True)
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SRV_DIR)
srv=http.server.ThreadingHTTPServer(("127.0.0.1",PORT+100),handler)
threading.Thread(target=srv.serve_forever,daemon=True).start()
url=f"http://127.0.0.1:{PORT+100}/live-contributors-2026-12-13.html"
print("NAVIGATING",url,flush=True)
c.send("browsingContext.navigate",{"context":ctx,"url":url,"wait":"none"},timeout=60)
# wait for load complete
t0=time.time(); last=None
while time.time()-t0 < 120:
    try:
        r=c.send("script.evaluate",{"expression":"JSON.stringify({rs:document.readyState,u:location.href})","target":{"context":ctx},"awaitPromise":False,"resultOwnership":"root"},timeout=30)
        d=json.loads(r.get("result",{}).get("value") or "{}")
        st=(d.get("rs"),"127.0.0.1" in d.get("u",""))
        if st!=last: print("  state ->",st,flush=True); last=st
        if st[1] and st[0]=="complete": break
    except Exception as e: print("poll",str(e)[:60],flush=True)
    time.sleep(0.3)
print("SETTLING 20s for profiler shutdown flush",flush=True)
time.sleep(20)
try: c.send("session.end",{},timeout=90)
except Exception as e: print("SESS END ERR",str(e)[:80],flush=True)
c.close()
# graceful close so MOZ_PROFILER_SHUTDOWN writes the dump
for _ in range(4):
    subprocess.run(["powershell.exe","-NoProfile","-Command",
      "$p=Get-Process -Id %d -ErrorAction SilentlyContinue; if($p){$p.CloseMainWindow()|Out-Null}"%proc.pid],capture_output=True)
    if os.path.exists(DUMP) and os.path.getsize(DUMP)>10000: break
    time.sleep(4)
for _ in range(180):
    if os.path.exists(DUMP) and os.path.getsize(DUMP)>10000:
        s1=os.path.getsize(DUMP); time.sleep(3); s2=os.path.getsize(DUMP)
        if s1==s2: print("DUMP OK size=%d"%s2,flush=True); break
    time.sleep(1)
else:
    print("NO DUMP",flush=True)
print("DONE run=%s dump=%s"%(RUN,DUMP),flush=True)

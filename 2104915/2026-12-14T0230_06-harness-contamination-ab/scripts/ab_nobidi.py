"""Experiment B: no-BiDi one-shot headless screenshot capture with profiler startup/shutdown."""
import json, os, subprocess, sys, time, http.server, threading, functools
BASE=r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic"
SRV_DIR=os.path.join(BASE,'evidence-snapshot')
PAGE='live-contributors-2026-12-13.html'
FF=r"C:\Program Files\Mozilla Firefox\firefox.exe"
TMP=r"S:\apps\llm\agentwork\.tmp\fontipc-harness-control\captures\B-nobidi"
MODE=sys.argv[1]; PORT=int(sys.argv[2])
PROFILE=os.path.join(TMP,'profile-'+MODE)
DUMP=os.path.join(TMP,'profile-%s.json'%MODE)
SHOT=os.path.join(TMP,'shot-%s.png'%MODE)
if os.path.isdir(PROFILE): subprocess.run(['cmd','/c','rmdir','/s','/q',PROFILE],capture_output=True)
os.makedirs(PROFILE,exist_ok=True)
if os.path.exists(DUMP): os.remove(DUMP)
handler=functools.partial(http.server.SimpleHTTPRequestHandler,directory=SRV_DIR)
srv=http.server.ThreadingHTTPServer(('127.0.0.1',PORT),handler)
threading.Thread(target=srv.serve_forever,daemon=True).start()
env=dict(os.environ)
env.update(MOZ_PROFILER_STARTUP='1',MOZ_PROFILER_STARTUP_ENTRIES='30000000',MOZ_PROFILER_STARTUP_INTERVAL='1',
           MOZ_PROFILER_STARTUP_FEATURES='cpu,js,leaf,stackwalk,responsiveness,ipcmessages,processcpu,seqstyle',
           MOZ_PROFILER_SHUTDOWN=DUMP)
t0=time.time()
try:
    subprocess.run([FF,'--headless','--new-instance','--no-remote','--profile',PROFILE,
      '--screenshot',SHOT,'--window-size=1280,942',f'http://127.0.0.1:{PORT}/{PAGE}'],
      env=env,capture_output=True,text=True,timeout=180)
except subprocess.TimeoutExpired:
    subprocess.run(["powershell.exe","-NoProfile","-Command",
      'Get-CimInstance Win32_Process -Filter "Name=\'firefox.exe\'" | Where-Object { $_.CommandLine -match "%s" } | ForEach-Object { taskkill /PID $_.ProcessId /T /F 2>&1 | Out-Null }'%MODE],capture_output=True)
wall=time.time()-t0
srv.shutdown()
print(json.dumps({'mode':MODE,'dump':os.path.exists(DUMP),'size':os.path.getsize(DUMP) if os.path.exists(DUMP) else 0,'wall':round(wall,2),'shot':os.path.exists(SHOT)}),flush=True)

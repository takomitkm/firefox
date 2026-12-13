import json, os, subprocess, sys, time
RUN = sys.argv[1]
URL = sys.argv[2]
FF = r"C:\Program Files\Mozilla Firefox\firefox.exe"
BASE = r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\bug-2104915"
PROF = os.path.join(r"S:\apps\llm\agentwork\.tmp\fxwall-2104915", "profile-shot-" + RUN)
DUMP = os.path.join(BASE, "bench-results", "profile-%s.json" % RUN)
SHOT = os.path.join(r"C:\Users\takomi\AppData\Local\Temp", "shot-%s.png" % RUN)
if os.path.isdir(PROF):
    subprocess.run(["cmd","/c","rmdir","/s","/q",PROF],capture_output=True)
os.makedirs(PROF, exist_ok=True)
if os.path.exists(DUMP): os.remove(DUMP)
env = dict(os.environ)
env["MOZ_PROFILER_STARTUP"]="1"
env["MOZ_PROFILER_STARTUP_ENTRIES"]="30000000"
env["MOZ_PROFILER_STARTUP_INTERVAL"]="1"
env["MOZ_PROFILER_STARTUP_FEATURES"]="cpu,js,leaf,stackwalk,responsiveness,ipcmessages,processcpu,seqstyle"
env["MOZ_PROFILER_SHUTDOWN"]=DUMP
t0=time.time()
p = subprocess.run([FF,"--headless","--new-instance","--no-remote","--profile",PROF,
    "--screenshot",SHOT,"--window-size=1280,942",URL],
    env=env, capture_output=True, text=True, timeout=300)
wall=time.time()-t0
print("exit=%s wall=%.2fs" % (p.returncode, wall), flush=True)
print("dump exists:", os.path.exists(DUMP), (os.path.getsize(DUMP) if os.path.exists(DUMP) else 0), flush=True)
if p.returncode!=0 or not os.path.exists(DUMP):
    print("stderr tail:", (p.stderr or '')[-400:], flush=True)

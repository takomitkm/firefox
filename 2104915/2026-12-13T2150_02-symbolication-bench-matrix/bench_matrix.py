"""No-probe alternating benchmark: headless --screenshot + MOZ_PROFILER_SHUTDOWN.
Each variant: own profile, own local HTTP server, fixed viewport 1280x942.
Records wall time, profile path, machine load. Preserves all outputs (never overwrites: run tag in name).
"""
import json, os, subprocess, sys, time, http.server, threading, functools
BASE=r"S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic"
VBASE=os.path.join(BASE,'variants')
RES=os.path.join(BASE,'bug-2104915','bench-results')
FF=r"C:\Program Files\Mozilla Firefox\firefox.exe"
TMP=r"S:\apps\llm\agentwork\.tmp\fxwall-2104915"
VARIANTS=sys.argv[1:] if len(sys.argv)>1 else ['f_original','f_nojs','f_nowall','f_visible','f_fixedcis','f_strip']
RUN=time.strftime('%H%M%S')
results=[]
for rep in range(1,4):
    order=VARIANTS if rep%2==1 else list(reversed(VARIANTS))
    for v in order:
        tag='m%s_r%d_%s'%(RUN,rep,v)
        prof=os.path.join(TMP,'profile-'+tag)
        dump=os.path.join(RES,'profile-%s.json'%tag)
        shot=os.path.join(r'C:\Users\takomi\AppData\Local\Temp','shot-%s.png'%tag)
        srvdir=os.path.join(VBASE,v)
        port=9900+rep*20+VARIANTS.index(v)
        if os.path.isdir(prof): subprocess.run(['cmd','/c','rmdir','/s','/q',prof],capture_output=True)
        os.makedirs(prof,exist_ok=True)
        srv=None
        try:
            handler=functools.partial(http.server.SimpleHTTPRequestHandler,directory=srvdir)
            srv=http.server.ThreadingHTTPServer(('127.0.0.1',port),handler)
            threading.Thread(target=srv.serve_forever,daemon=True).start()
        except Exception as e:
            print('server err',v,e,flush=True); continue
        env=dict(os.environ)
        env.update(MOZ_PROFILER_STARTUP='1',MOZ_PROFILER_STARTUP_ENTRIES='30000000',
                   MOZ_PROFILER_STARTUP_INTERVAL='1',
                   MOZ_PROFILER_STARTUP_FEATURES='cpu,js,leaf,stackwalk,responsiveness,ipcmessages,processcpu,seqstyle',
                   MOZ_PROFILER_SHUTDOWN=dump)
        t0=time.time()
        try:
            p=subprocess.run([FF,'--headless','--new-instance','--no-remote','--profile',prof,
                '--screenshot',shot,'--window-size=1280,942',f'http://127.0.0.1:{port}/index.html'],
                env=env,capture_output=True,text=True,timeout=180)
            wall=time.time()-t0
        except subprocess.TimeoutExpired:
            wall=time.time()-t0
            subprocess.run(['powershell.exe','-NoProfile','-Command',
                'Get-CimInstance Win32_Process -Filter "Name=\'firefox.exe\'" | Where-Object { $_.CommandLine -match "%s" } | ForEach-Object { taskkill /PID $_.ProcessId /T /F 2>&1 | Out-Null }'%tag],capture_output=True)
        # machine load
        try:
            load=subprocess.run(['powershell.exe','-NoProfile','-Command',
                '(Get-CimInstance Win32_Processor).LoadPercentage'],capture_output=True,text=True).stdout.strip()
        except Exception: load='?'
        rec={'tag':tag,'variant':v,'rep':rep,'wall':round(wall,2),
             'profile':dump if os.path.exists(dump) else None,
             'profile_mb':round(os.path.getsize(dump)/1e6,1) if os.path.exists(dump) else 0,
             'cpu_load':load}
        results.append(rec)
        print(json.dumps(rec),flush=True)
        srv.shutdown()
# save
out=os.path.join(RES,'matrix-%s.json'%RUN)
json.dump({'run':RUN,'results':results},open(out,'w',encoding='utf-8'),indent=1)
print('MATRIX DONE',out,flush=True)

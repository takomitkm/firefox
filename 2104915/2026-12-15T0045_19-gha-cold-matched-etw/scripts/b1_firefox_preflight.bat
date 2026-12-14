@echo off
setlocal
set W=C:\Windows\Temp\b1run
if not exist "%W%" mkdir "%W%"
copy /Y "S:\apps\llm\agentwork\.tmp\fontipc-2104915-etw\scripts\FFIPC-B1.wprp" "%W%\FFIPC-B1.wprp" > "%W%\copy.log" 2>&1
copy /Y "S:\apps\llm\agentwork\.tmp\fontipc-path-b-investigation\instrumentation\gha-repro-extract\fixtures\live-contributors-2026-12-13.html" "%W%\live-contributors-2026-12-13.html" >> "%W%\copy.log" 2>&1
set PROF=%W%\profile-b1
set DUMP=%W%\profile-b1.json
set SHOT=%W%\shot-b1.png
if exist "%PROF%" rmdir /s /q "%PROF%"
mkdir "%PROF%"
set MOZ_PROFILER_STARTUP=1
set MOZ_PROFILER_STARTUP_ENTRIES=30000000
set MOZ_PROFILER_STARTUP_INTERVAL=1
set MOZ_PROFILER_STARTUP_FEATURES=cpu,js,leaf,stackwalk,responsiveness,ipcmessages,processcpu,seqstyle
set MOZ_PROFILER_SHUTDOWN=%DUMP%
wpr -start "%W%\FFIPC-B1.wprp!FFIPC" -filemode > "%W%\wpr-start.log" 2>&1
echo START_RC=%errorlevel% >> "%W%\status.log"
start "" /B cmd /c "python -m http.server 9161 --bind 127.0.0.1 --directory %W% > %W%\http.log 2>&1"
ping -n 2 127.0.0.1 >nul
start "" /B "C:\Program Files\Mozilla Firefox\firefox.exe" --headless --new-instance --no-remote --profile "%PROF%" --screenshot "%SHOT%" --window-size=1280,942 "http://127.0.0.1:9161/live-contributors-2026-12-13.html" > "%W%\ff.out" 2>&1
ping -n 5 127.0.0.1 >nul
wpr -stop "%W%\b1-run.etl" "B1 Firefox matched warm preflight" -force > "%W%\wpr-stop.log" 2>&1
echo STOP_RC=%errorlevel% >> "%W%\status.log"
for %%F in ("%W%\b1-run.etl") do echo ETL_BYTES=%%~zF >> "%W%\status.log"
if exist "%DUMP%" for %%F in ("%DUMP%") do echo PROFILE_BYTES=%%~zF >> "%W%\status.log"
certutil -hashfile "%W%\b1-run.etl" SHA256 >> "%W%\status.log" 2>&1
certutil -hashfile "%W%\live-contributors-2026-12-13.html" SHA256 >> "%W%\status.log" 2>&1
icacls "%W%" /grant Everyone:(OI)(CI)R /T > "%W%\icacls.log" 2>&1
echo BAT_DONE >> "%W%\status.log"
endlocal

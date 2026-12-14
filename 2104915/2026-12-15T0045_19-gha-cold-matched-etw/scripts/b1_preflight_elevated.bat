@echo off
setlocal
set W=C:\Windows\Temp\b1preflight
if not exist "%W%" mkdir "%W%"
copy /Y "S:\apps\llm\agentwork\.tmp\fontipc-2104915-etw\scripts\FFIPC-B1.wprp" "%W%\FFIPC-B1.wprp" > "%W%\copy.log" 2>&1
wpr -start "%W%\FFIPC-B1.wprp!FFIPC" -filemode > "%W%\wpr-start.log" 2>&1
echo START_RC=%errorlevel% >> "%W%\status.log"
ping -n 2 127.0.0.1 >nul
wpr -stop "%W%\b1-preflight.etl" "B1 preflight" -force > "%W%\wpr-stop.log" 2>&1
echo STOP_RC=%errorlevel% >> "%W%\status.log"
for %%F in ("%W%\b1-preflight.etl") do echo ETL_BYTES=%%~zF >> "%W%\status.log"
certutil -hashfile "%W%\b1-preflight.etl" SHA256 >> "%W%\status.log" 2>&1
icacls "%W%" /grant Everyone:(OI)(CI)R /T > "%W%\icacls.log" 2>&1
echo BAT_DONE >> "%W%\status.log"
endlocal

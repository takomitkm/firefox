@echo off
set LOG=S:\apps\llm\agentwork\.tmp\fontipc-2104915-etw\etl\wstart_test.log
wpr -start "S:\apps\llm\agentwork\.tmp\fontipc-2104915-etw\scripts\FFIPC.wprp!FFIPC.Light.File" -filemode > "%LOG%" 2>&1
echo START_RC=%errorlevel% >> "%LOG%"
wpr -status >> "%LOG%" 2>&1
wpr -cancel >> "%LOG%" 2>&1
echo CANCEL_RC=%errorlevel% >> "%LOG%"

@echo off
echo HELLO-S > "S:\apps\llm\agentwork\.tmp\fontipc-2104915-etw\etl\_crosswrite.txt"
if errorlevel 1 echo WRITE_S_FAIL> "C:\PerfLogs\_wtest_marker.txt"
echo HELLO-C > "C:\PerfLogs\_crosswriteC.txt"
echo done rc=%errorlevel%

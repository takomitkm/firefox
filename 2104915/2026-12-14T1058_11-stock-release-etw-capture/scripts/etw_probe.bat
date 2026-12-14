@echo off
REM Elevated ETW probe: user-mode Firefox provider + minimal kernel. Run via gsudo.
echo === whoami ===
whoami
echo === create user-mode FF provider trace ===
logman create trace FFProbeUser -p "{c923f508-96e4-5515-e32c-7539d1b10504}" 0x1 0xff -o "C:\PerfLogs\ffprobe_user.etl" -f bincirc -max 32
echo create-exit=%errorlevel%
logman start FFProbeUser
echo start-exit=%errorlevel%
logman query FFProbeUser -ets
logman stop FFProbeUser
logman delete FFProbeUser
echo === create kernel trace ===
logman create trace FFProbeKernel -p "Windows Kernel Trace" 0x66 -o "C:\PerfLogs\ffprobe_kernel.etl" -f bincirc -max 32
echo kcreate-exit=%errorlevel%
logman start FFProbeKernel
echo kstart-exit=%errorlevel%
logman query FFProbeKernel -ets
logman stop FFProbeKernel
logman delete FFProbeKernel
echo DONE

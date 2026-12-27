@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv || goto failed
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import torch,numpy" >nul 2>&1
if errorlevel 1 (
  "%PY%" -m pip install torch --index-url https://download.pytorch.org/whl/cpu || goto failed
  "%PY%" -m pip install "numpy>=1.26,<3" || goto failed
)
echo 1 - Simulated XML demo
echo 2 - Read new Sysmon events on this computer. Research scores only.
echo 3 - Run live Windows integration twice (304 harmless process launches total).
choice /c 123 /n
if errorlevel 4 goto failed
if errorlevel 3 goto check
if errorlevel 2 goto live
"%PY%" live.py --demo || goto failed
pause
exit /b 0
:live
"%PY%" live.py || goto failed
exit /b 0
:check
if not exist private mkdir private
for %%i in (1 2) do (
  "%PY%" test_checkpoint.py >"private\windows-check-%%i.txt" 2>&1
  if errorlevel 1 (
    type "private\windows-check-%%i.txt"
    goto failed
  )
  type "private\windows-check-%%i.txt"
)
pause
exit /b 0
:failed
echo See the error above. Live mode needs Windows and an existing readable Sysmon Operational channel.
pause
exit /b 1

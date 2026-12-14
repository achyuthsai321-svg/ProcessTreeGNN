@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv || goto failed
)
.venv\Scripts\python.exe -m pip install "psutil>=5.9,<8" || goto failed
.venv\Scripts\python.exe monitor.py --browser || goto failed
exit /b 0
:failed
echo Check the error above and confirm Python 3.12 and the Python launcher are installed.
pause
exit /b 1

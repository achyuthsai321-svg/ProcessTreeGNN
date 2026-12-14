@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv || goto failed
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install torch --index-url https://download.pytorch.org/whl/cpu || goto failed
"%PY%" -m pip install -r requirements.txt || goto failed
"%PY%" -m unittest -v || goto failed
echo Enter 1 to replay the included weights or 2 to train all five models and evaluate RADAR.
choice /c 12 /n
if errorlevel 2 goto train
"%PY%" replay.py || goto failed
start "" "study\full42\report.html"
pause
exit /b 0
:train
set "RUN=private\study-%RANDOM%"
"%PY%" reproduce.py "%RUN%" || goto failed
start "" "%RUN%\results\full42\report.html"
pause
exit /b 0
:failed
echo Check the terminal error. This launcher requires the Python 3.12 launcher and internet.
pause
exit /b 1

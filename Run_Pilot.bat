@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv || goto failed
)
set "PY=.venv\Scripts\python.exe"
set "RUN=private\pilot-%RANDOM%"
"%PY%" -m pip install torch --index-url https://download.pytorch.org/whl/cpu || goto failed
"%PY%" -m pip install -r requirements.txt || goto failed
"%PY%" -m unittest -v || goto failed
"%PY%" fetch.py || goto failed
"%PY%" data.py private\raw "%RUN%\graphs" || goto failed
"%PY%" train.py "%RUN%\graphs" "%RUN%\result" --pilot || goto failed
start "" "%RUN%\result\report.html"
pause
exit /b 0
:failed
echo Read the error above. The pilot needs Python 3.12, the launcher and internet access.
pause
exit /b 1

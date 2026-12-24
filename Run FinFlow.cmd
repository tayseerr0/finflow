@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))"
  if errorlevel 1 (
    echo FinFlow needs Python 3.10 or later from https://www.python.org/downloads/
    goto failed
  )
  py -3 -m venv .venv
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import fastapi, uvicorn; from langgraph.types import Overwrite, Send" 2>nul
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" serve.py --open
if errorlevel 1 goto failed
exit /b 0
:failed
echo FinFlow could not start. Check the message above and README.md.
pause
exit /b 1

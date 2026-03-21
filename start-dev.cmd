@echo off
setlocal
set ROOT=%~dp0

if not exist "%ROOT%\.venv\Scripts\python.exe" (
  echo [error] Missing .venv\Scripts\python.exe
  echo [hint] Run: python -m venv .venv
  echo [hint] Run: .venv\Scripts\python.exe -m pip install -r backend\requirements.txt
  exit /b 1
)

"%ROOT%\.venv\Scripts\python.exe" "%ROOT%scripts\dev.py" %*

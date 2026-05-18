@echo off
setlocal

cd /d "%~dp0backend"

if not exist ".venv\Scripts\activate.bat" (
  echo Backend virtual environment was not found.
  echo Create it with:
  echo   cd backend
  echo   python -m venv .venv
  echo   .\.venv\Scripts\activate
  echo   pip install -r requirements.txt
  exit /b 1
)

call ".venv\Scripts\activate.bat"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

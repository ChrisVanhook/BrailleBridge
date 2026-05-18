@echo off
setlocal

cd /d "%~dp0frontend"

if not exist "node_modules" (
  echo Frontend dependencies were not found.
  echo Install them with:
  echo   cd frontend
  echo   npm install
  exit /b 1
)

npm run dev

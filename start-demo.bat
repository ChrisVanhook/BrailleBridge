@echo off
setlocal

echo Starting BrailleBridge demo...
echo.

start "BrailleBridge Backend" cmd /k "%~dp0start-backend.bat"

echo Waiting a few seconds for the backend to start...
timeout /t 5 /nobreak >nul

start "BrailleBridge Frontend" cmd /k "%~dp0start-frontend.bat"

echo.
echo Backend API docs:
echo   http://127.0.0.1:8000/docs
echo.
echo Frontend dev server:
echo   Vite usually starts at http://localhost:5173/
echo   If 5173 is busy, check the frontend terminal for the actual URL.
echo.
echo Both servers are running in separate terminal windows.

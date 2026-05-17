@echo off
echo ========================================
echo   SentinelCore Quick Demo
echo ========================================
echo.

REM Check if server is already running
echo Checking if server is already running...
curl -s http://localhost:8000/health >nul 2>&1
if %errorlevel% equ 0 (
    echo [OK] Server is already running!
    goto :open_browser
)

echo [INFO] Starting SentinelCore server...
echo.
start "SentinelCore Server" cmd /k "cd /d %~dp0 && python -m uvicorn backend.main:app --reload"

echo [INFO] Waiting for server to start...
timeout /t 5 /nobreak >nul

:wait_loop
curl -s http://localhost:8000/health >nul 2>&1
if %errorlevel% neq 0 (
    echo [WAIT] Server starting...
    timeout /t 2 /nobreak >nul
    goto :wait_loop
)

echo [OK] Server is ready!
echo.

:open_browser
echo ========================================
echo   Opening Dashboard...
echo ========================================
echo.
echo Dashboard: http://localhost:8000
echo API Docs:  http://localhost:8000/docs
echo.

REM Open dashboard in default browser
start http://localhost:8000

echo.
echo ========================================
echo   Demo is Ready!
echo ========================================
echo.
echo Next steps:
echo 1. Dashboard is open in your browser
echo 2. Use PowerShell commands from DEMO_SCRIPT.md
echo 3. Or use the API docs at /docs
echo.
echo Press any key to exit...
pause >nul

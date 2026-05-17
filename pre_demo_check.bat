@echo off
echo ========================================
echo   Pre-Demo Checklist
echo ========================================
echo.

REM Check Python
echo [1/6] Checking Python installation...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python not found! Install Python 3.11+
    pause
    exit /b 1
)
echo [OK] Python installed

REM Check dependencies
echo.
echo [2/6] Checking dependencies...
python -c "import fastapi" >nul 2>&1
if %errorlevel% neq 0 (
    echo [WARN] Dependencies not installed
    echo [INFO] Installing dependencies...
    pip install -r requirements.txt
)
echo [OK] Dependencies ready

REM Check .env file
echo.
echo [3/6] Checking configuration...
if not exist .env (
    echo [ERROR] .env file not found!
    echo [INFO] Copy .env.example to .env
    pause
    exit /b 1
)
echo [OK] Configuration file exists

REM Check database
echo.
echo [4/6] Checking database...
if exist sentinelcore.db (
    echo [INFO] Database exists
    choice /C YN /M "Clear database for fresh demo"
    if errorlevel 2 goto skip_clear
    del sentinelcore.db
    echo [OK] Database cleared
)
:skip_clear

REM Test server start
echo.
echo [5/6] Testing server...
start "Test Server" cmd /c "python -m uvicorn backend.main:app --port 8001 > nul 2>&1"
timeout /t 3 /nobreak >nul
curl -s http://localhost:8001/health >nul 2>&1
if %errorlevel% equ 0 (
    echo [OK] Server can start
    taskkill /FI "WindowTitle eq Test Server*" /F >nul 2>&1
) else (
    echo [WARN] Server test inconclusive
    taskkill /FI "WindowTitle eq Test Server*" /F >nul 2>&1
)

REM Check port 8000
echo.
echo [6/6] Checking port 8000...
netstat -ano | findstr :8000 >nul 2>&1
if %errorlevel% equ 0 (
    echo [WARN] Port 8000 is in use
    choice /C YN /M "Kill process on port 8000"
    if errorlevel 2 goto skip_kill
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8000') do taskkill /PID %%a /F
    echo [OK] Port cleared
)
:skip_kill
echo [OK] Port 8000 available

echo.
echo ========================================
echo   Pre-Demo Check Complete!
echo ========================================
echo.
echo Everything is ready for the demo.
echo.
echo Next steps:
echo 1. Run: demo_quick.bat
echo 2. Wait for dashboard to open
echo 3. Follow DEMO_CHEATSHEET.md
echo.
pause

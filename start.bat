@echo off
echo ====================================
echo SentinelCore - Startup Script
echo ====================================
echo.

REM Check if .env exists, if not create from example
if not exist ".env" (
    echo [1/3] Creating .env from .env.example...
    copy .env.example .env
    echo [INFO] Generating the encryption key and login secret and saving them to .env...
    python generate_key.py
    echo [WARN] Back up .env: without its key, stored data cannot be recovered.
    echo.
) else (
    echo [1/3] .env file found, skipping key generation.
    echo.
)

REM Start the FastAPI server
echo [2/3] Starting SentinelCore backend...
echo Server will be available at: http://localhost:8000
echo API Documentation: http://localhost:8000/docs
echo.

python -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000

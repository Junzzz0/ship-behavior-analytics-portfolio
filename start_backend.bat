@echo off
echo ========================================
echo Ship Behavior Analysis System - Backend
echo ========================================
echo.

cd /d "%~dp0"

if not exist .env (
    echo Copy .env.example to .env and configure your local MySQL connection.
    exit /b 1
)

echo [2/2] Starting backend service...
echo.
echo Backend URL: http://localhost:5000
echo.
echo ========================================
python -m backend.app

pause

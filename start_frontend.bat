@echo off
echo ========================================
echo Ship Behavior Analysis System - Frontend
echo ========================================
echo.

cd /d "%~dp0frontend"

echo [1/3] Checking node_modules...
if not exist "node_modules" (
    echo Installing dependencies...
    call npm ci
    if errorlevel 1 (
        echo ERROR: Failed to install dependencies
        pause
        exit /b 1
    )
)

echo [2/3] Setting environment variables...
set VITE_API_BASE=http://localhost:5000

echo [3/3] Starting frontend service...
echo.
echo Frontend URL: http://localhost:5173
echo Make sure backend is running at: http://localhost:5000
echo.
echo ========================================
call npm run dev

pause

@echo off
title AutoCare AI - New Laptop 1-Click Setup & Launcher
echo ======================================================================
echo           AutoCare AI - Automated 1-Click Setup for Team
echo ======================================================================
echo.

cd /d "%~dp0"

echo [1/4] Checking Python installation...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not in PATH!
    echo Please install Python 3.10+ from python.org and check "Add Python to PATH".
    pause
    exit /b 1
)
echo [OK] Python is available.
echo.

echo [2/4] Initializing backend configuration...
if not exist "backend\.env" (
    if exist "backend\.env.example" (
        copy /y "backend\.env.example" "backend\.env" >nul
        echo [OK] Created backend\.env from backend\.env.example.
    )
) else (
    echo [OK] Existing backend\.env preserved.
)
echo.

echo [3/4] Installing Python backend dependencies...
pip install -r backend\requirements.txt
if %errorlevel% neq 0 (
    echo [WARNING] Some dependencies failed; verify Python 3.10-3.13 x64 if ONNX/FAISS fails.
)
echo.

echo [4/4] Launching AutoCare AI Web Portal...
call OPEN_WEBSITE.bat

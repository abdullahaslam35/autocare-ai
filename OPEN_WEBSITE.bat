@echo off
title AutoCare AI Web Portal & Mobile Launcher
echo ======================================================================
echo           Starting AutoCare AI Web Portal (Desktop ^& Mobile)
echo ======================================================================
echo.

cd /d "%~dp0backend"

:: Detect Local Network IP for Phone & Friends
for /f "usebackq tokens=*" %%i in (`python -c "import socket; s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(('8.8.8.8', 80)); print(s.getsockname()[0]); s.close()" 2^>nul`) do set LOCAL_IP=%%i
if "%LOCAL_IP%"=="" set LOCAL_IP=127.0.0.1

netstat -ano | findstr :8000 | findstr LISTENING >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] AutoCare server is starting on port 8000 ^(0.0.0.0^)...
    start /b python -m uvicorn autocare.api:app --host 0.0.0.0 --port 8000
    echo [INFO] Waiting for AI runtime ^(ONNX INT8 + FAISS + Triage^) to become healthy...
) else (
    echo [OK] AutoCare server is already active on port 8000.
)

:: Proper synchronous health wait before launching browser
powershell -NoProfile -Command "for ($i=0; $i -lt 50; $i++) { try { $r = Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/api/v1/health -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; Start-Sleep -Milliseconds 500 }; exit 1" >nul 2>&1
if %errorlevel% equ 0 (
    echo [OK] AutoCare server is healthy and ready!
) else (
    echo [WARNING] Server is still warming up; please refresh in a few seconds if needed.
)

echo [INFO] Opening Web Portal in your default browser...
start http://localhost:8000/app/#/dashboard

echo ======================================================================
echo [DESKTOP] Open on this computer:
echo           http://localhost:8000/app/#/dashboard
echo.
echo [MOBILE / PHONE] Open on your smartphone ^(connect to same Wi-Fi^):
echo           http://%LOCAL_IP%:8000/app/#/dashboard
echo ======================================================================
echo.
pause

@echo off
REM AutoCare AI - start the API and web UI. Double-click this file.
cd /d "%~dp0"
if exist ".venv\Scripts\activate.bat" call .venv\Scripts\activate.bat

if not defined AUTOCARE_DATABASE_URL set AUTOCARE_DATABASE_URL=sqlite:///autocare.db
if not defined AUTOCARE_ML_BACKEND set AUTOCARE_ML_BACKEND=models

echo.
echo Starting AutoCare AI ^(ONNX INT8 + FAISS + Triage^)...
echo When "Application startup complete" appears (~9s), open: http://localhost:8000/app/#/dashboard
echo Keep this window open. Press Ctrl+C to stop.
echo.
python -m uvicorn autocare.api:app --host 0.0.0.0 --port 8000
pause

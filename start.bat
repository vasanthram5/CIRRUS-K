@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
  echo [CIRRUS-K] Python was not found on PATH.
  echo Install Python 3.11 or newer and add it to PATH, then rerun start.bat.
  pause
  exit /b 1
)

python --version
python -c "import fastapi,uvicorn,sqlalchemy,pydantic_settings" >nul 2>&1
if errorlevel 1 (
  echo [CIRRUS-K] Installing required local Python dependencies...
  python -m pip install -e "."
  if errorlevel 1 (
    echo [CIRRUS-K] Dependency installation failed.
    pause
    exit /b 1
  )
)

echo.
echo Starting CIRRUS-K at http://127.0.0.1:8000
echo API documentation: http://127.0.0.1:8000/docs
echo Press Ctrl+C in this window to stop the application.
echo.

start "" "http://127.0.0.1:8000"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

if errorlevel 1 (
  echo.
  echo [CIRRUS-K] The application stopped with an error.
  pause
)

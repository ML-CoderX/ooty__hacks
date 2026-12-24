@echo off
setlocal
cd /d "%~dp0"
set "UV_CACHE_DIR=%CD%\work\.uvcache"
curl.exe -fsS --max-time 2 --noproxy "*" http://127.0.0.1:8765/api/runs >nul 2>nul
if not errorlevel 1 (
  start "" "http://127.0.0.1:8765/"
  exit /b
)
echo Shola Signal - Keep this window open. If needed, refresh the browser when the server is ready.
if not exist ".venv\Scripts\python.exe" (
  uv sync --frozen --python 3.13
  if errorlevel 1 goto failed
)
start "" /b powershell.exe -NoProfile -Command "for ($i=0; $i -lt 60; $i++) { try { $null=Invoke-RestMethod -Uri 'http://127.0.0.1:8765/api/runs' -TimeoutSec 1; Start-Process 'http://127.0.0.1:8765/'; break } catch { Start-Sleep -Seconds 1 } }"
".venv\Scripts\python.exe" app.py
if not errorlevel 1 exit /b
:failed
echo Unable to start. Check ORCHESTRATE.md for recovery.
pause

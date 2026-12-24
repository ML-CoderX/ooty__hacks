@echo off
setlocal
cd /d "%~dp0"
set "PYTHONDONTWRITEBYTECODE=1"
if not exist ".venv\Scripts\python.exe" goto missing
curl.exe -fsS --max-time 2 --noproxy "*" http://127.0.0.1:8888/api/runs >nul 2>nul
if not errorlevel 1 (
  start "" "http://127.0.0.1:8888/"
  exit /b
)
echo Shola Unified: http://127.0.0.1:8888/
echo Keep this window open while using Shola.
start "" /b powershell.exe -NoProfile -Command "for ($i=0; $i -lt 120; $i++) { try { $null=Invoke-RestMethod -Uri 'http://127.0.0.1:8888/api/runs' -TimeoutSec 1; Start-Process 'http://127.0.0.1:8888/'; break } catch { Start-Sleep -Seconds 1 } }"
".venv\Scripts\python.exe" -B -m unified.server
if not errorlevel 1 exit /b
:missing
echo Unable to start Shola Unified. Check the local Python environment.
pause

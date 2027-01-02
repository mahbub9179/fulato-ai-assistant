@echo off
rem Opens the desktop app. It starts the assistant engine by itself.
cd /d "%~dp0"
if exist "release\tauri\FULATO.exe" (
  start "" "release\tauri\FULATO.exe"
) else if exist "release\FULATO.exe" (
  start "" "release\FULATO.exe"
) else if exist ".venv\Scripts\python.exe" (
  rem No desktop app on this PC yet: the engine starts and the same screens open in the browser.
  start "FULATO" /min run.bat
  powershell -NoProfile -Command "for ($i = 0; $i -lt 60; $i++) { try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8765/api/ping -TimeoutSec 1 | Out-Null; break } catch { Start-Sleep -Milliseconds 500 } }; Start-Process http://127.0.0.1:8765"
) else (
  echo FULATO is not installed yet. Run Install-Assistant.bat first.
  pause
)

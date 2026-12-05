@echo off
rem Opens the desktop app. It starts the assistant engine by itself.
cd /d "%~dp0"
if exist "release\FULATO.exe" (
  start "" "release\FULATO.exe"
) else if exist "app\node_modules\electron\dist\electron.exe" (
  start "" "app\node_modules\electron\dist\electron.exe" "app"
) else (
  echo The desktop app is not built yet. Run Install-Assistant.bat first.
  pause
)

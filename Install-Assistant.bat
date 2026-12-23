@echo off
chcp 65001 >nul
title FULATO setup
cd /d "%~dp0"

set "NO_PAUSE="
for %%A in (%*) do if /I "%%~A"=="--no-pause" set "NO_PAUSE=1"

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup\bootstrap.ps1"
if errorlevel 1 (
    echo.
    echo Automatic prerequisite setup failed. See the message above.
    if not defined NO_PAUSE pause
    exit /b 1
)

for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "$m=[Environment]::GetEnvironmentVariable('Path','Machine');$u=[Environment]::GetEnvironmentVariable('Path','User');Write-Output ($m+';'+$u)"`) do set "PATH=%%P;%USERPROFILE%\.local\bin;%LOCALAPPDATA%\Programs\uv;%LOCALAPPDATA%\Programs\Ollama;C:\Program Files\Git\cmd;C:\Program Files\nodejs"

where uv >nul 2>nul || (echo uv was not found in PATH. Close this window and run Install-Assistant.bat again. & if not defined NO_PAUSE pause & exit /b 1)
if not exist ".venv\Scripts\python.exe" uv venv .venv --python ">=3.11.5,<3.12"
uv pip install --python .venv\Scripts\python.exe -q rich requests psutil
.venv\Scripts\python.exe setup\install.py %*
set "EXIT_CODE=%ERRORLEVEL%"
echo.
if not defined NO_PAUSE pause
exit /b %EXIT_CODE%

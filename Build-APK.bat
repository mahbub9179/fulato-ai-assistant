@echo off
rem Builds the Android app into release\FULATO.apk (uses the JDK and Android SDK in tools\).
cd /d "%~dp0"
set "JAVA_HOME=%~dp0tools\jdk"
set "ANDROID_HOME=%~dp0tools\android-sdk"
if not exist "%JAVA_HOME%\bin\java.exe" (echo JDK not found in tools\jdk & pause & exit /b 1)
cd /d "%~dp0app"
call npm run build || exit /b 1
call npx cap sync android || exit /b 1
cd /d "%~dp0app\android"
call "%~dp0app\android\gradlew.bat" assembleDebug || (pause & exit /b 1)
cd /d "%~dp0"
if not exist release mkdir release
copy /y "app\android\app\build\outputs\apk\debug\app-debug.apk" "release\FULATO.apk"
echo.
echo Done: release\FULATO.apk  - copy it to your phone and install it.
pause

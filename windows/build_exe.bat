@echo off
rem Virtual Launchpad - membuat VirtualLaunchpad.exe lalu installer VirtualLaunchpad-Setup.exe
rem Jalankan di PC Windows yang punya Python 3. Hasil ada di windows\dist\.
rem Pengguna akhir cukup menjalankan VirtualLaunchpad-Setup.exe, tanpa Python.
setlocal
cd /d "%~dp0.."

set "BUILD_ENV=%CD%\windows\build_env"
set "PY=%BUILD_ENV%\Scripts\python.exe"

py -3 -c "import sys" >nul 2>nul
if errorlevel 1 goto :no_python

if not exist "%PY%" (
    echo ==> Membuat virtual environment build
    py -3 -m venv "%BUILD_ENV%" || goto :fail
)

echo ==> Memasang PyInstaller, pywebview, dan python-rtmidi
"%PY%" -m pip install --upgrade pip pyinstaller pywebview python-rtmidi || goto :fail

echo ==> Membuat VirtualLaunchpad.exe
"%PY%" -m PyInstaller --noconfirm --clean --onefile --windowed --name VirtualLaunchpad ^
  --paths "%CD%" ^
  --hidden-import rtmidi --hidden-import license ^
  --collect-all webview ^
  --add-data "index.html;." --add-data "styles.css;." --add-data "config.js;." ^
  --add-data "obs.js;." --add-data "app.js;." --add-data "sounds;sounds" ^
  --distpath "%CD%\windows\dist" --workpath "%CD%\windows\build" --specpath "%CD%\windows" ^
  windows\launcher.py || goto :fail

set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC goto :no_iscc

echo ==> Membuat installer VirtualLaunchpad-Setup.exe
"%ISCC%" windows\setup.iss || goto :fail
echo.
echo Selesai: %CD%\windows\dist\VirtualLaunchpad-Setup.exe
pause
exit /b 0

:no_iscc
echo.
echo Selesai: %CD%\windows\dist\VirtualLaunchpad.exe
echo Installer setup belum dibuat karena Inno Setup 6 belum terpasang.
echo Pasang dari https://jrsoftware.org/isinfo.php lalu jalankan build_exe.bat lagi.
pause
exit /b 0

:no_python
echo Python 3 belum terpasang. Pasang dari https://www.python.org/downloads/ lalu jalankan lagi.
pause
exit /b 1

:fail
echo.
echo GAGAL. Lihat pesan di atas.
pause
exit /b 1

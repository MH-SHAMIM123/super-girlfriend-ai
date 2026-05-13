@echo off
REM Safe manual deploy: run this from Explorer (double-click) or CMD — NOT from Cursor.
setlocal EnableExtensions
cd /d "%~dp0"

where py >nul 2>&1
if errorlevel 1 (
  echo ERROR: Python launcher "py" not found. Install Python 3.10+ from python.org and retry.
  pause
  exit /b 1
)

echo Repository: %CD%
echo Using: py -3
echo.
echo Step 1: pip upgrade + requirements (may take several minutes^)...
py -3 -m pip install --upgrade pip
if errorlevel 1 goto :fail
py -3 -m pip install -r requirements.txt --timeout 1000
if errorlevel 1 goto :fail

echo.
echo Step 2: verify.py...
py -3 verify.py
if errorlevel 1 goto :fail

echo.
echo Step 3: PyInstaller (high CPU/RAM — close other heavy apps first^)...
REM Set SGF_PYI_CLEAN=0 before running this script to skip --clean for faster rebuilds.
py -3 build_exe.py
if errorlevel 1 goto :fail

echo.
echo SUCCESS. Expected executable:
echo   %CD%\dist\SuperGirlfriend\SuperGirlfriend.exe
if exist "dist\SuperGirlfriend\SuperGirlfriend.exe" (
  dir "dist\SuperGirlfriend\SuperGirlfriend.exe"
) else (
  echo WARNING: EXE not found at expected path. Check dist\ for output folder name.
)
pause
exit /b 0

:fail
echo.
echo FAILED — see messages above.
pause
exit /b 1

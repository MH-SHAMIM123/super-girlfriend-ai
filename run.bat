@echo off
setlocal EnableExtensions
cd /d "%~dp0"

if not exist ".venv\Scripts\activate.bat" (
  echo [Super Girlfriend] Virtual environment not found. Run setup.bat first.
  exit /b 1
)

call ".venv\Scripts\activate.bat"
python -m girlfriend %*
set EXITCODE=%ERRORLEVEL%
exit /b %EXITCODE%

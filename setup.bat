@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo [Super Girlfriend] Creating folder structure...

call :mk "girlfriend\ai_models"
call :mk "girlfriend\commands"
call :mk "girlfriend\core"
call :mk "girlfriend\ui\assets\girl_sprites"
call :mk "girlfriend\ui\assets\sounds"
call :mk "girlfriend\data\vectors"
call :mk "girlfriend\data\logs"
call :mk "girlfriend\plugins\examples"
call :mk "girlfriend\utils"
call :mk "girlfriend\tests"

if not exist "girlfriend\data\logs\app.log" (
  type nul > "girlfriend\data\logs\app.log"
)

python -m venv .venv 2>nul
if exist ".venv\Scripts\activate.bat" (
  call ".venv\Scripts\activate.bat"
  python -m pip install --upgrade pip
  pip install -r requirements.txt
) else (
  echo WARNING: Could not create venv automatically. Install Python 3.10+ and retry.
)

echo.
echo Done. Next: copy .env.example to .env and run: python verify.py
exit /b 0

:mk
if not exist "%~1\" mkdir "%~1"
exit /b 0

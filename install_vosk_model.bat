@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "MODEL_DIR=girlfriend\data\vosk-model"
set "MODEL_ZIP=vosk-model-small-en-us-0.15.zip"
set "MODEL_URL=https://alphacephei.com/vosk/models/%MODEL_ZIP%"

if exist "%MODEL_DIR%\am\" (
  echo [Super Girlfriend] Vosk model already present at %MODEL_DIR%
  exit /b 0
)

echo [Super Girlfriend] Downloading offline STT model ^(%MODEL_ZIP%^)...
echo Target: %MODEL_DIR%

if not exist "girlfriend\data\" mkdir "girlfriend\data"

where curl >nul 2>nul
if errorlevel 1 (
  echo curl not found. Download manually from %MODEL_URL%
  echo Extract the folder to %MODEL_DIR% or set VOSK_MODEL_PATH in .env
  exit /b 1
)

curl -L -o "%MODEL_ZIP%" "%MODEL_URL%"
if errorlevel 1 (
  echo Download failed.
  exit /b 1
)

where tar >nul 2>nul
if not errorlevel 1 (
  tar -xf "%MODEL_ZIP%" -C "girlfriend\data"
  if exist "girlfriend\data\vosk-model-small-en-us-0.15" (
    move "girlfriend\data\vosk-model-small-en-us-0.15" "%MODEL_DIR%"
  )
) else (
  echo Extract %MODEL_ZIP% into girlfriend\data\ and rename to vosk-model
  exit /b 1
)

del "%MODEL_ZIP%" 2>nul
echo Done. Offline STT model installed at %MODEL_DIR%
exit /b 0

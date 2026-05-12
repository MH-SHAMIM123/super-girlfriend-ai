@echo off
setlocal EnableExtensions
cd /d "%~dp0"

where ollama >nul 2>nul
if errorlevel 1 (
  echo [Super Girlfriend] Ollama is not installed or not on PATH.
  echo Install from https://ollama.com/download then re-run this script.
  exit /b 1
)

echo [Super Girlfriend] Pulling recommended local models into Ollama...
ollama pull llama3.2
if errorlevel 1 exit /b 1

ollama pull mistral
if errorlevel 1 exit /b 1

echo.
echo Done. Set OLLAMA_MODEL in your .env to the tag you prefer ^(e.g. llama3.2^).
echo Start Ollama service, then run the app with run.bat

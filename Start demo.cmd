@echo off
cd /d "%~dp0"
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
set "MODEL="
if exist ".models\qwen3-0.6b\model.safetensors" set "MODEL=--model .models/qwen3-0.6b"
echo Starting AislePilot. Close this window to stop the local simulator.
"%PY%" -m aislepilot serve --open %MODEL%
if errorlevel 1 pause

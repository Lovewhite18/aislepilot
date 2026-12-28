@echo off
cd /d "%~dp0"
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
echo AislePilot - local model and two aligned tracker logs. Press Ctrl+C to stop.
"%PY%" -m aislepilot.planner_lab --server ".local\llama\llama-server.exe" --weights ".models\qwen3-4b-instruct.gguf" --open %*
if errorlevel 1 pause

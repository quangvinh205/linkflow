@echo off
cd /d "%~dp0"
if exist "%~dp0..\tools\ffmpeg\bin" set "PATH=%~dp0..\tools\ffmpeg\bin;%PATH%"
if exist "%~dp0..\tools\nodejs" set "PATH=%~dp0..\tools\nodejs;%PATH%"
if exist "D:\Antigravity_Data\tools\ffmpeg\bin" set "PATH=D:\Antigravity_Data\tools\ffmpeg\bin;%PATH%"
if exist "D:\Antigravity_Data\tools\nodejs" set "PATH=D:\Antigravity_Data\tools\nodejs;%PATH%"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.bat first.
  pause
  exit /b 1
)
where ffmpeg >nul 2>&1 || echo [Warning] FFmpeg not found in PATH.
where node >nul 2>&1 || echo [Warning] Node.js not found in PATH.
echo Open http://127.0.0.1:8000 in your browser.
".venv\Scripts\python.exe" -X utf8 run.py

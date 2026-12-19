@echo off
cd /d "%~dp0"
if exist "%~dp0..\tools\ffmpeg\bin" set "PATH=%~dp0..\tools\ffmpeg\bin;%PATH%"
if exist "%~dp0..\tools\nodejs" set "PATH=%~dp0..\tools\nodejs;%PATH%"
if exist "D:\Antigravity_Data\tools\ffmpeg\bin" set "PATH=D:\Antigravity_Data\tools\ffmpeg\bin;%PATH%"
if exist "D:\Antigravity_Data\tools\nodejs" set "PATH=D:\Antigravity_Data\tools\nodejs;%PATH%"
set "WHEEL_ARGS="
if exist "%~dp0..\cache\wheels" set "WHEEL_ARGS=--find-links %~dp0..\cache\wheels"
if not defined WHEEL_ARGS if exist "D:\Antigravity_Data\cache\wheels" set "WHEEL_ARGS=--find-links D:\Antigravity_Data\cache\wheels"
python -m venv --without-pip .venv
if errorlevel 1 goto fail
python -m pip --python .venv install %WHEEL_ARGS% -r requirements.txt -r requirements\douyin.txt
if errorlevel 1 goto fail
where ffmpeg >nul 2>&1 || echo [Warning] FFmpeg not found in PATH. MP4 conversion will not work.
where node >nul 2>&1 || echo [Warning] Node.js not found in PATH. Some YouTube links may fail.
echo Setup complete. Run start.bat.
pause
exit /b 0
:fail
echo Setup failed. Check Python, network and the error above.
pause
exit /b 1

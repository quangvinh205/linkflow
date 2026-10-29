@echo off
cd /d "%~dp0"
python -m venv --without-pip .venv
if errorlevel 1 goto fail
python -m pip --python .venv install -r requirements.txt -r requirements\douyin.txt
if errorlevel 1 goto fail
echo Setup complete. Run start.bat.
pause
exit /b 0
:fail
echo Setup failed. Check Python, network and the error above.
pause
exit /b 1

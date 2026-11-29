@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Environment not found. Run SETUP_FIRST_TIME.bat first.
    pause
    exit /b 1
)
echo Applying pending database migrations...
.venv\Scripts\python.exe manage.py migrate
if errorlevel 1 goto failed
echo Checking WoodFlow owner account and address areas...
.venv\Scripts\python.exe manage.py ensure_woodflow_setup
if errorlevel 1 goto failed
echo Starting WoodFlow...
.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
pause
exit /b 0
:failed
echo A required database command failed. Review the error above.
pause
exit /b 1

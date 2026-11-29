@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo WoodFlow - First-time project setup
echo ==========================================

py --version >nul 2>&1
if errorlevel 1 goto no_python

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    py -m venv .venv
    if errorlevel 1 goto failed
)

echo Upgrading pip...
.venv\Scripts\python.exe -m pip install --upgrade pip
if errorlevel 1 goto failed

echo Installing project requirements...
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed

echo Applying database migrations...
.venv\Scripts\python.exe manage.py migrate
if errorlevel 1 goto failed

echo Creating the initial WoodFlow owner account (only if it does not already exist)...
.venv\Scripts\python.exe manage.py bootstrap_woodflow_admin
if errorlevel 1 goto failed

echo Importing the curated bilingual delivery areas for all 27 governorates...
.venv\Scripts\python.exe manage.py import_woodflow_delivery_areas
if errorlevel 1 goto failed

echo.
echo Setup completed.
echo Initial owner login (first installation only): woodflow / woodflow
echo IMPORTANT: Sign in and change the default password immediately.
echo Delivery fees are blank and all curated areas start outside delivery coverage.
echo Open Website Administration ^> Delivery Areas to enable service and enter fees.
echo Then run RUN_WOODFLOW.bat.
echo.
pause
exit /b 0

:no_python
echo Python was not found. Install Python 3.11 or later and enable the Python launcher.
pause
exit /b 1

:failed
echo Setup stopped because a required installation or database command failed. Review the error above.
pause
exit /b 1

@echo off
setlocal
title Funnel Detective
rem Double-click this file to start Funnel Detective and open it in your default browser.
rem Keep this window open while you use the app; close it to stop the server.

cd /d "%~dp0"
set "PORT=8501"
set "URL=http://localhost:%PORT%"

rem --- Already running? Just open the browser. ---------------------------------
netstat -ano | findstr /r /c:":%PORT% .*LISTENING" >nul
if %errorlevel%==0 (
    echo Funnel Detective is already running at %URL%
    start "" "%URL%"
    timeout /t 3 >nul
    exit /b 0
)

rem --- First start: create the Python environment. -----------------------------
if not exist ".venv\Scripts\python.exe" (
    echo First start: setting up the Python environment. This takes a few minutes...
    py -3.12 -m venv .venv
    if errorlevel 1 (
        echo.
        echo Python 3.12 was not found. Install it, then run this file again:
        echo     winget install --id Python.Python.3.12 -e
        pause
        exit /b 1
    )
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo Installing the required packages failed. Check your internet connection and try again.
        pause
        exit /b 1
    )
)

rem --- Start the server and open the browser once it is up. --------------------
echo Starting Funnel Detective at %URL%
echo Keep this window open while you use the app. Close it (or press Ctrl+C) to stop the server.
echo.
start "" /b cmd /c "timeout /t 6 >nul & start "" "%URL%""
rem --server.address localhost: only this computer can open the app (uploads stay private).
".venv\Scripts\python.exe" -m streamlit run app.py --server.port %PORT% --server.address localhost --server.headless true

echo.
echo The Funnel Detective server has stopped.
pause

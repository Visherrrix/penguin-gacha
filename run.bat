@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -m penguin_gacha
) else (
    python -m penguin_gacha
)
if errorlevel 1 (
    echo.
    echo Could not start the game. Install Python 3.12 with Tkinter: https://www.python.org/downloads/
    pause
)
endlocal

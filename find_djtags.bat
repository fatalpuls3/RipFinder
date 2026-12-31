@echo off
setlocal
title DJ Tag Finder

set "PY=E:\tools\whisper-venv\Scripts\python.exe"
set "SCRIPT=%~dp0make_report.py"

if not exist "%PY%" goto nopy
if not exist "%SCRIPT%" goto noscript

REM One pass: speech + mix check -> single HTML report written INTO the scanned folder

:askdir
echo.
set "DIR="
set /p "DIR=Folder to scan (required): "
if not defined DIR goto askdir
set "DIR=%DIR:"=%"
if "%DIR:~-1%"=="\" set "DIR=%DIR:~0,-1%"
if not exist "%DIR%\" goto baddir

echo.
set "MODEL="
set /p "MODEL=Model - tiny/base/small/medium (press Enter for small): "
if not defined MODEL set "MODEL=small"

echo.
echo Scanning: %DIR%
echo Model:    %MODEL%
echo.

"%PY%" "%SCRIPT%" "%DIR%" --model %MODEL%

REM Open the newest report in the scanned folder (default browser)
echo.
for /f "delims=" %%f in ('dir /b /o-d "%DIR%\RipFinder-*.html" 2^>nul') do (
    start "" "%DIR%\%%f"
    goto opened
)
echo No RipFinder report found in %DIR%
goto pause_it

:opened
echo Report opened in your browser.
goto pause_it

:pause_it
pause
exit /b

:baddir
echo That folder doesn't exist. Try again.
goto askdir

:nopy
echo Can't find the venv Python at:
echo   %PY%
pause
exit /b 1

:noscript
echo Can't find make_report.py next to this .bat file:
echo   %SCRIPT%
pause
exit /b 1

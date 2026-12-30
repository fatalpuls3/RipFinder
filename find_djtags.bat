@echo off
setlocal
title DJ Tag Finder

set "PY=E:\tools\whisper-venv\Scripts\python.exe"
set "SCRIPT=%~dp0find_tags.py"

if not exist "%PY%" goto nopy
if not exist "%SCRIPT%" goto noscript

REM Results (FoundVocals.txt / fullreview.txt) get saved next to this .bat file
cd /d "%~dp0"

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

echo.
if exist "%~dp0FoundVocals.txt" start "" notepad "%~dp0FoundVocals.txt"
if exist "%~dp0fullreview.txt" start "" notepad "%~dp0fullreview.txt"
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
echo Can't find find_tags.py next to this .bat file:
echo   %SCRIPT%
pause
exit /b 1

@echo off
setlocal
title DJ Tag Finder

set "PY=E:\tools\whisper-venv\Scripts\python.exe"
set "SCRIPT=%~dp0find_tags.py"
set "MIXSCRIPT=%~dp0find_mixes.py"

if not exist "%PY%" goto nopy
if not exist "%SCRIPT%" goto noscript

REM Results (FoundVocals.txt / fullreview.txt / MixCheck.txt) get saved next to this .bat file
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
set "MIX="
set /p "MIX=Also check if tracks are from a DJ mix? (y/N): "

echo.
echo Scanning: %DIR%
echo Model:    %MODEL%
echo Mix check: %MIX%
echo.

"%PY%" "%SCRIPT%" "%DIR%" --model %MODEL%

if /i "%MIX%"=="y" (
    if exist "%MIXSCRIPT%" (
        "%PY%" "%MIXSCRIPT%" "%DIR%"
    ) else (
        echo find_mixes.py is missing - skipping mix check.
    )
)

echo.
if exist "%~dp0FoundVocals.txt" start "" notepad "%~dp0FoundVocals.txt"
if exist "%~dp0fullreview.txt" start "" notepad "%~dp0fullreview.txt"
if exist "%~dp0MixCheck.txt" start "" notepad "%~dp0MixCheck.txt"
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

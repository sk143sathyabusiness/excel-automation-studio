@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (set "PYTHON=python") else (set "PYTHON=py -3")
if not exist wheelhouse mkdir wheelhouse
%PYTHON% -m pip download -r requirements.txt --only-binary=:all: -d wheelhouse
if errorlevel 1 echo Download failed. Use a matching Windows Python version and architecture.
pause

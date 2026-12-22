@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || goto failed
where py >nul 2>nul
if errorlevel 1 (
  set "PYTHON=python"
) else (
  set "PYTHON=py -3"
)
%PYTHON% -c "import sys; assert sys.version_info >= (3,10), 'Python 3.10+ required'"
if errorlevel 1 goto failed
%PYTHON% setup_preflight.py path
if errorlevel 11 goto failed
if errorlevel 10 goto longpath
if errorlevel 1 goto failed
if not exist ".venv\Scripts\python.exe" %PYTHON% -m venv .venv
if errorlevel 1 goto failed
if exist "wheelhouse\*.whl" (
  ".venv\Scripts\python.exe" -m pip install --no-index --find-links wheelhouse -r requirements.txt
) else (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
if errorlevel 1 goto failed
".venv\Scripts\python.exe" setup_preflight.py runtime
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m unittest discover -s tests -p "test_*.py"
if errorlevel 1 goto failed
echo Setup completed. Double-click Launch-Studio.bat in %CD%.
if not defined EAS_INSTALLING pause
exit /b 0
:longpath
if defined EAS_INSTALLING goto failed
echo.
echo This folder is too deeply nested for a reliable Windows installation.
echo A fresh installation can be made in "%LOCALAPPDATA%\ExcelAutomationStudio".
echo Your existing Input, Workspace and settings files are not moved or deleted.
echo Copy or import any required data separately after installation.
choice /C YN /N /M "Install to the shorter folder now? [Y/N] "
if errorlevel 2 exit /b 1
if not errorlevel 1 goto failed
call "%~dp0Install-Studio.bat"
exit /b %errorlevel%
:failed
echo Setup failed. Read the specific check or test error above.
echo For path or DLL failures, extract fresh to C:\EAS or use Install-Studio.bat.
if not defined EAS_INSTALLING pause
exit /b 1

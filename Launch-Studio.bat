@echo off
setlocal
cd /d "%~dp0"
echo Excel Automation Studio V2.8.0 - isolated release
echo Default URL: http://127.0.0.1:8781
echo Running from: %CD%
if not exist ".venv\Scripts\python.exe" (
  echo Run Setup.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" setup_preflight.py runtime
if errorlevel 1 (
  echo Startup blocked by a dependency or installation-path problem. Run Setup.bat or Install-Studio.bat.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -c "import pyxlsb; assert pyxlsb.__version__ == '1.0.10'; import sys; sys.path.insert(0,'backend'); import studio; assert studio.VERSION == '2.8.0'"
if errorlevel 1 (
  echo Dependency or release verification failed. Extract the complete V2.8.0 package and run Setup.bat.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" backend\studio.py %*
pause

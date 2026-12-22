@echo off
setlocal DisableDelayedExpansion
for %%I in ("%~dp0.") do set "SOURCE=%%~fI"
set "TARGET=%LOCALAPPDATA%\ExcelAutomationStudio"
set "EAS_INSTALLING=1"
if /I "%SOURCE%"=="%TARGET%" goto setup
if not exist "%TARGET%" mkdir "%TARGET%"
if not exist "%TARGET%" goto failed
robocopy "%SOURCE%" "%TARGET%" /E /XD Workspace Input .venv .venv-old __pycache__ /XF settings.json /R:1 /W:1 >nul
if errorlevel 8 goto failed
:setup
if not exist "%TARGET%\Input" mkdir "%TARGET%\Input"
cd /d "%TARGET%" || goto failed
call Setup.bat
if errorlevel 1 goto failed
powershell -NoProfile -Command "$w=New-Object -ComObject WScript.Shell; $p=[Environment]::GetFolderPath('Desktop'); $s=$w.CreateShortcut((Join-Path $p 'Excel Automation Studio.lnk')); $s.TargetPath=(Join-Path $env:LOCALAPPDATA 'ExcelAutomationStudio\Launch-Studio.bat'); $s.WorkingDirectory=(Join-Path $env:LOCALAPPDATA 'ExcelAutomationStudio'); $s.Save()"
if errorlevel 1 echo Shortcut creation failed. Launch manually from the installation folder.
echo Installed to "%TARGET%"
echo Existing Input and Workspace files were left in their original locations.
echo Use the desktop shortcut or Launch-Studio.bat in the installed folder.
pause
exit /b 0
:failed
echo Installation failed. Review the error above. No existing Input or Workspace data was deleted.
pause
exit /b 1

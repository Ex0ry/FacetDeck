@echo off
setlocal
rem Use native Windows PowerShell modules, even from a PowerShell 7 shell.
set "PSModulePath="
cd /d "%~dp0"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -File "%~dp0windows\setup.ps1" %*
if errorlevel 1 (
    echo Setup failed. Review the error above.
    if /i not "%~1"=="-SkipRegistration" pause
    exit /b 1
)
echo FacetDeck is ready. Open FacetDeck.exe to start.
if /i not "%~1"=="-SkipRegistration" pause

@echo off
REM ============================================================
REM  fix-npm-path.bat
REM  Permanently add C:\Program Files\nodejs to user-level PATH
REM  so `npm` is callable from any new cmd.exe / PowerShell.
REM
REM  Run this ONCE (no admin needed) then close & reopen your
REM  terminal windows.
REM ============================================================

setlocal
set "NODE_DIR=C:\Program Files\nodejs"

echo.
echo === Current user-level PATH (last 5 entries) ===
powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('Path', 'User') -split ';' | Select-Object -Last 5"
echo.

REM Skip if already present
echo %PATH% | findstr /I /C:"%NODE_DIR%" >nul
if %ERRORLEVEL% EQU 0 (
  echo [OK] %NODE_DIR% is already on the PATH.
  echo       If `npm` still doesn't work, close ALL open terminals and reopen.
  goto :end
)

echo === Adding %NODE_DIR% to user PATH via PowerShell ===
powershell -NoProfile -Command ^
  "$p = [Environment]::GetEnvironmentVariable('Path', 'User');" ^
  "if ($p -notlike '*%NODE_DIR%*') {" ^
  "  [Environment]::SetEnvironmentVariable('Path', $p + ';%NODE_DIR%', 'User');" ^
  "  Write-Host '  + Added.';" ^
  "} else { Write-Host '  (already present)' }"

if %ERRORLEVEL% NEQ 0 (
  echo.
  echo [FAILED] Could not modify the registry. Try running as Administrator.
  exit /b 1
)

echo.
echo === Done. ===
echo   1) Close ALL currently-open cmd / PowerShell / Git Bash windows.
echo   2) Reopen a fresh cmd.exe and try:
echo        npm --version
echo        node --version
echo.

:end
endlocal

@echo off
rem Start a shell with this checkout's activate.ps1, bypassing the default
rem execution policy. %~dp0. avoids a trailing backslash inside the quotes.
setlocal
cd /d "%~dp0."
where pwsh >nul 2>&1
if %ERRORLEVEL%==0 (
  pwsh -NoExit -NoProfile -ExecutionPolicy Bypass -Command "Set-Location -LiteralPath '%~dp0.'; . .\activate.ps1"
) else (
  powershell -NoExit -NoProfile -ExecutionPolicy Bypass -Command "Set-Location -LiteralPath '%~dp0.'; . .\activate.ps1"
)

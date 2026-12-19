@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "PS=pwsh"
where pwsh >nul 2>nul
if errorlevel 1 set "PS=powershell"
title PC One-Click Root - NX701J
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0pc_root.ps1" %*
echo.
pause
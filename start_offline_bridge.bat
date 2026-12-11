@echo off
title Single Hand DJ - Offline MP3 Bridge
echo ============================================
echo   Single Hand DJ - Local Offline MP3 Bridge
echo   Listening on http://127.0.0.1:8765
echo ============================================
echo.
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 "%~dp0offline_bridge.py" %*
) else (
  python "%~dp0offline_bridge.py" %*
)
pause

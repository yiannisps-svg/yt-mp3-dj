@echo off
title Single Hand DJ - Offline MP3 Bridge
if /i "%~1"=="--console" goto :console_mode

where pyw >nul 2>nul
if not errorlevel 1 (
  start "" pyw -3 "%~dp0offline_bridge.py" --tray %*
  goto :eof
)

where pythonw >nul 2>nul
if not errorlevel 1 (
  start "" pythonw "%~dp0offline_bridge.py" --tray %*
  goto :eof
)

where py >nul 2>nul
if not errorlevel 1 (
  start /min "" py -3 "%~dp0offline_bridge.py" --tray %*
  goto :eof
)

where python >nul 2>nul
if not errorlevel 1 (
  start /min "" python "%~dp0offline_bridge.py" --tray %*
  goto :eof
)

echo [ERROR] Python was not found in PATH for this Windows user.
echo Install Python from https://www.python.org/downloads/ ^(check "Add python.exe to PATH" and "Install for all users"^).
pause
goto :eof

:console_mode
echo ============================================
echo   Single Hand DJ - Local Offline MP3 Bridge
echo   Listening on http://127.0.0.1:8765 ^(Console Mode^)
echo ============================================
echo.
where py >nul 2>nul
if not errorlevel 1 (
  py -3 "%~dp0offline_bridge.py" %*
  pause
  goto :eof
)

where python >nul 2>nul
if not errorlevel 1 (
  python "%~dp0offline_bridge.py" %*
  pause
  goto :eof
)

echo [ERROR] Python ^('py' or 'python'^) was not found in PATH for this Windows user.
echo Install Python from https://www.python.org/downloads/ ^(check "Add python.exe to PATH" and "Install for all users"^).
pause
goto :eof

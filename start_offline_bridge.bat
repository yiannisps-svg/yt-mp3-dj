@echo off
title Single Hand DJ - Offline MP3 Bridge
if /i "%~1"=="--console" (
  echo ============================================
  echo   Single Hand DJ - Local Offline MP3 Bridge
  echo   Listening on http://127.0.0.1:8765 ^(Console Mode^)
  echo ============================================
  echo.
  where py >nul 2>nul
  if %errorlevel%==0 (
    py -3 "%~dp0offline_bridge.py" %*
  ) else (
    python "%~dp0offline_bridge.py" %*
  )
  pause
  goto :eof
)

where pyw >nul 2>nul
if %errorlevel%==0 (
  start "" pyw -3 "%~dp0offline_bridge.py" --tray %*
  goto :eof
)

where pythonw >nul 2>nul
if %errorlevel%==0 (
  start "" pythonw "%~dp0offline_bridge.py" --tray %*
  goto :eof
)

where py >nul 2>nul
if %errorlevel%==0 (
  start /min "" py -3 "%~dp0offline_bridge.py" --tray %*
  goto :eof
)

start /min "" python "%~dp0offline_bridge.py" --tray %*

@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"

for /r "third_party\OpenNI2" %%f in (NiViewer.exe) do (
  echo %%~ff | findstr /l /i /c:"\Win64-Release\tools\NiViewer\NiViewer.exe" >nul
  if not errorlevel 1 (
    echo Starting Win64 NiViewer:
    echo %%~ff
    "%%~ff"
    if errorlevel 1 (
      echo.
      echo NiViewer failed to start. Exit code: !errorlevel!
    ) else (
      echo.
      echo NiViewer has exited.
    )
    pause
    goto :eof
  )
)

echo Win64 NiViewer.exe was not found.
echo Run setup_openni_windows.bat first, or check that OpenNI was fully extracted.
pause

@echo off
setlocal
title VafaSoft Image Optimizer Pro - Inno Setup Builder

set "SETUP_DIR=%~dp0"
if "%SETUP_DIR:~-1%"=="\" set "SETUP_DIR=%SETUP_DIR:~0,-1%"
set "ROOT_DIR=%SETUP_DIR%\.."
set "ISCC_EXE=C:\Program Files\Inno Setup 7\ISCC.exe"
set "ISS_FILE=%SETUP_DIR%\VafaSoft_Setup.iss"
set "SRC_EXE=%ROOT_DIR%\dist\nuitka_standalone\main.dist\VafaSoft_Image_Optimizer_Pro.exe"

echo ============================================================
echo   VafaSoft Image Optimizer Pro - Setup Builder (Inno 7)
echo ============================================================
echo.

if not exist "%ISCC_EXE%" (
    echo [ERROR] Inno Setup compiler not found at:
    echo         "%ISCC_EXE%"
    pause
    exit /b 1
)

if not exist "%SRC_EXE%" (
    echo [ERROR] Nuitka standalone build not found at:
    echo         "%SRC_EXE%"
    echo         Please build the Nuitka standalone EXE first.
    pause
    exit /b 1
)

if not exist "%SETUP_DIR%\Output" mkdir "%SETUP_DIR%\Output"

echo [INFO] Compiling Inno Setup installer...
"%ISCC_EXE%" "%ISS_FILE%"
if errorlevel 1 (
    echo.
    echo [ERROR] Inno Setup compilation failed!
    pause
    exit /b 1
)

echo.
echo [OK] Setup created successfully in:
echo      "%SETUP_DIR%\Output"
echo ============================================================
pause
exit /b 0

@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
title VafaSoft Image Optimizer Pro - Backup ^& Build Tool

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"
set "APP_DIR=%ROOT_DIR%\VafaSoft_Image_Optimizer"
set "ENTRY_SCRIPT=%APP_DIR%\main.py"
set "ICON_PATH=%APP_DIR%\assets\app_icon.ico"
set "APP_NAME=VafaSoft_Image_Optimizer_Pro"

echo ============================================================
echo   VafaSoft Image Optimizer Pro - Backup ^& Build System
echo ============================================================
echo.
echo   [1] Backup Project Only (.zip)
echo   [2] Build EXE - PyInstaller (OneFile)
echo   [3] Build EXE - Nuitka (Standalone / Folder with DLLs)
echo   [4] Run ALL (Backup + PyInstaller OneFile + Nuitka Standalone)
echo   [0] Exit
echo.
set /p "CHOICE=Select an option [1-4, default=4]: "
if "%CHOICE%"=="" set "CHOICE=4"

if "%CHOICE%"=="0" goto :eof
if "%CHOICE%"=="1" goto :DO_BACKUP
if "%CHOICE%"=="2" goto :DO_PYINSTALLER
if "%CHOICE%"=="3" goto :DO_NUITKA
if "%CHOICE%"=="4" goto :DO_ALL

echo Invalid selection.
pause
exit /b 1

:DO_ALL
call :BACKUP_PROJECT
if errorlevel 1 goto :BUILD_ERROR
call :BUILD_PYINSTALLER
if errorlevel 1 goto :BUILD_ERROR
call :BUILD_NUITKA
if errorlevel 1 goto :BUILD_ERROR
goto :DONE

:DO_BACKUP
call :BACKUP_PROJECT
if errorlevel 1 goto :BUILD_ERROR
goto :DONE

:DO_PYINSTALLER
call :BUILD_PYINSTALLER
if errorlevel 1 goto :BUILD_ERROR
goto :DONE

:DO_NUITKA
call :BUILD_NUITKA
if errorlevel 1 goto :BUILD_ERROR
goto :DONE

:: ============================================================
:: 1. PROJECT BACKUP (Clean ZIP excluding build/dist/cache)
:: ============================================================
:BACKUP_PROJECT
echo.
echo [STEP 1] Creating clean project backup...
set "BACKUP_DIR=%ROOT_DIR%\backups"
if not exist "%BACKUP_DIR%" mkdir "%BACKUP_DIR%"

for /f "usebackq delims=" %%I in (`powershell -NoProfile -Command "Get-Date -Format 'yyyyMMdd_HHmmss'"`) do set "STAMP=%%I"
set "STAGE_DIR=%TEMP%\VafaSoft_Backup_%STAMP%"
set "ZIP_PATH=%BACKUP_DIR%\VafaSoft_Image_Optimizer_Backup_%STAMP%.zip"

if exist "%STAGE_DIR%" rmdir /s /q "%STAGE_DIR%"
mkdir "%STAGE_DIR%"

robocopy "%ROOT_DIR%" "%STAGE_DIR%" /E /XD "__pycache__" ".git" ".venv" "venv" "build" "dist" "backups" ".pytest_cache" /XF "*.pyc" "*.pyo" "*.spec~" >nul
if errorlevel 8 (
    echo [ERROR] Robocopy failed while staging backup files.
    exit /b 1
)

powershell -NoProfile -Command "Compress-Archive -Path '%STAGE_DIR%\*' -DestinationPath '%ZIP_PATH%' -CompressionLevel Optimal -Force"
set "ZIP_ERR=%errorlevel%"
if exist "%STAGE_DIR%" rmdir /s /q "%STAGE_DIR%"

if not "%ZIP_ERR%"=="0" (
    echo [ERROR] Failed to create backup archive.
    exit /b 1
)
echo [OK] Backup created: "%ZIP_PATH%"
exit /b 0

:: ============================================================
:: 2. PYINSTALLER BUILD (ONEFILE MODE)
:: ============================================================
:BUILD_PYINSTALLER
echo.
echo [STEP 2] Building EXE with PyInstaller (--onefile)...
python -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] PyInstaller is not installed. Run: pip install pyinstaller
    exit /b 1
)

set "PYI_DIST=%ROOT_DIR%\dist\pyinstaller_onefile"
set "PYI_WORK=%ROOT_DIR%\build\pyinstaller_onefile"
if not exist "%PYI_DIST%" mkdir "%PYI_DIST%"

python -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name "%APP_NAME%" ^
    --icon "%ICON_PATH%" ^
    --paths "%APP_DIR%" ^
    --distpath "%PYI_DIST%" ^
    --workpath "%PYI_WORK%" ^
    --specpath "%PYI_WORK%" ^
    --add-data "%APP_DIR%\assets;assets" ^
    --add-data "%APP_DIR%\config;config" ^
    --add-data "%APP_DIR%\lang;lang" ^
    --hidden-import "PIL._tkinter_finder" ^
    --collect-all "psd_tools" ^
    --collect-all "skimage" ^
    "%ENTRY_SCRIPT%"

if errorlevel 1 (
    echo [ERROR] PyInstaller OneFile build failed.
    exit /b 1
)
echo [OK] PyInstaller OneFile EXE ready: "%PYI_DIST%\%APP_NAME%.exe"
exit /b 0

:: ============================================================
:: 3. NUITKA BUILD (STANDALONE MODE - EXE + SIDE FILES)
:: ============================================================
:BUILD_NUITKA
echo.
echo [STEP 3] Building EXE with Nuitka (--standalone)...
python -m nuitka --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Nuitka is not installed. Run: pip install nuitka
    exit /b 1
)

set "NUITKA_DIST=%ROOT_DIR%\dist\nuitka_standalone"
if not exist "%NUITKA_DIST%" mkdir "%NUITKA_DIST%"

python -m nuitka ^
    --standalone ^
    --assume-yes-for-downloads ^
    --windows-console-mode=disable ^
    --enable-plugin=pyside6 ^
    --windows-icon-from-ico="%ICON_PATH%" ^
    --include-data-dir="%APP_DIR%\assets=assets" ^
    --include-data-dir="%APP_DIR%\config=config" ^
    --include-data-dir="%APP_DIR%\lang=lang" ^
    --include-package=core ^
    --include-package=ui ^
    --output-dir="%NUITKA_DIST%" ^
    --output-filename="%APP_NAME%.exe" ^
    "%ENTRY_SCRIPT%"

if errorlevel 1 (
    echo [ERROR] Nuitka Standalone build failed.
    exit /b 1
)
echo [OK] Nuitka Standalone build ready in: "%NUITKA_DIST%"
exit /b 0

:BUILD_ERROR
echo.
echo [FAILED] Operation stopped due to an error.
pause
exit /b 1

:DONE
echo.
echo ============================================================
echo   All selected tasks completed successfully!
echo ============================================================
pause
exit /b 0

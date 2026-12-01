@echo off
setlocal
title VafaSoft Shell Extension DLL Builder (MSVC x64)

set "PROJ_DIR=%~dp0"
if "%PROJ_DIR:~-1%"=="\" set "PROJ_DIR=%PROJ_DIR:~0,-1%"
set "ROOT_DIR=%PROJ_DIR%\.."
set "OUT_BIN=%PROJ_DIR%\bin"
set "ASSETS_DIR=%ROOT_DIR%\VafaSoft_Image_Optimizer\assets"
set "VCVARS64=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"

if not exist "%VCVARS64%" (
    echo [ERROR] vcvars64.bat not found at:
    echo         "%VCVARS64%"
    exit /b 1
)

call "%VCVARS64%" >nul
if errorlevel 1 (
    echo [ERROR] Failed to initialize Visual Studio x64 environment.
    exit /b 1
)

if not exist "%OUT_BIN%" mkdir "%OUT_BIN%"

if exist "%OUT_BIN%\VafaSoftShellExt64.dll.old" del /F /Q "%OUT_BIN%\VafaSoftShellExt64.dll.old" >nul 2>&1
if exist "%OUT_BIN%\VafaSoftShellExt64.dll" (
    del /F /Q "%OUT_BIN%\VafaSoftShellExt64.dll" >nul 2>&1
    if exist "%OUT_BIN%\VafaSoftShellExt64.dll" move /Y "%OUT_BIN%\VafaSoftShellExt64.dll" "%OUT_BIN%\VafaSoftShellExt64.dll.old" >nul 2>&1
)

echo [INFO] Compiling VafaSoftShellExt64.dll ...
cl.exe /nologo /O2 /EHsc /MT /W3 /LD ^
    "%PROJ_DIR%\VafaSoftShellExt.cpp" ^
    /Fe:"%OUT_BIN%\VafaSoftShellExt64.dll" ^
    /Fo:"%OUT_BIN%\VafaSoftShellExt.obj" ^
    /link /DEF:"%PROJ_DIR%\VafaSoftShellExt.def"

if errorlevel 1 (
    echo [ERROR] Compilation failed!
    exit /b 1
)

if exist "%ASSETS_DIR%\VafaSoftShellExt64.dll.old" del /F /Q "%ASSETS_DIR%\VafaSoftShellExt64.dll.old" >nul 2>&1
copy /Y "%OUT_BIN%\VafaSoftShellExt64.dll" "%ASSETS_DIR%\VafaSoftShellExt64.dll" >nul 2>&1
if errorlevel 1 (
    move /Y "%ASSETS_DIR%\VafaSoftShellExt64.dll" "%ASSETS_DIR%\VafaSoftShellExt64.dll.old" >nul 2>&1
    copy /Y "%OUT_BIN%\VafaSoftShellExt64.dll" "%ASSETS_DIR%\VafaSoftShellExt64.dll" >nul
)

set "NUITKA_ASSETS=%ROOT_DIR%\dist\nuitka_standalone\main.dist\assets"
if exist "%NUITKA_ASSETS%" (
    if exist "%NUITKA_ASSETS%\VafaSoftShellExt64.dll.old" del /F /Q "%NUITKA_ASSETS%\VafaSoftShellExt64.dll.old" >nul 2>&1
    copy /Y "%OUT_BIN%\VafaSoftShellExt64.dll" "%NUITKA_ASSETS%\VafaSoftShellExt64.dll" >nul 2>&1
    if errorlevel 1 (
        move /Y "%NUITKA_ASSETS%\VafaSoftShellExt64.dll" "%NUITKA_ASSETS%\VafaSoftShellExt64.dll.old" >nul 2>&1
        copy /Y "%OUT_BIN%\VafaSoftShellExt64.dll" "%NUITKA_ASSETS%\VafaSoftShellExt64.dll" >nul
    )
)
echo [OK] Built and copied to:
echo      "%OUT_BIN%\VafaSoftShellExt64.dll"
echo      "%ASSETS_DIR%\VafaSoftShellExt64.dll"
exit /b 0

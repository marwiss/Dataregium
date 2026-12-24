@echo off
rem This file was generated with the assistance of an AI coding tool.
rem Dataregium @VERSION@ on this computer (Windows): fetches what it needs the first time, then starts it.
rem Everything lies in one folder, which is removed to uninstall. Nothing is reachable from other computers.
setlocal EnableExtensions DisableDelayedExpansion
title Dataregium

set "version=@VERSION@"
set "bundle_sum=@SHA256@"
set "uv=0.14.0"
set "bundle=https://github.com/marwiss/Dataregium/releases/download/v%version%/dataregium-local-%version%.tar.gz"
if defined DATAREGIUM_BUNDLE set "bundle=%DATAREGIUM_BUNDLE%"
set "home=%LOCALAPPDATA%\Dataregium"
if defined DATAREGIUM_HOME set "home=%DATAREGIUM_HOME%"
set "app=%home%\app-%version%"
rem Windows' own programs, by their full names: another tar or curl may stand first on PATH.
set "bin=%SystemRoot%\System32"

set "system=x86_64-pc-windows-msvc"
set "uv_sum=4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f"
if /i "%PROCESSOR_ARCHITECTURE%"=="ARM64" set "system=aarch64-pc-windows-msvc"
if /i "%PROCESSOR_ARCHITEW6432%"=="ARM64" set "system=aarch64-pc-windows-msvc"
if "%system%"=="aarch64-pc-windows-msvc" set "uv_sum=8499027486706f43a068b484e8ff22cc2eafe84d9207da46de848832544ff404"

if exist "%app%\ready" goto start
echo Fetching Dataregium %version% to %home%, the first time only ...
if exist "%app%" rmdir /s /q "%app%"
mkdir "%app%" || goto failed
call :fetch "https://github.com/astral-sh/uv/releases/download/%uv%/uv-%system%.zip" "%app%\uv.zip" %uv_sum% || goto failed
"%bin%\tar.exe" -xf "%app%\uv.zip" -C "%app%" || goto failed
call :fetch "%bundle%" "%app%\bundle.tar.gz" %bundle_sum% || goto failed
"%bin%\tar.exe" -xzf "%app%\bundle.tar.gz" -C "%app%" || goto failed
set "UV_CACHE_DIR=%app%\cache"
set "UV_PYTHON_INSTALL_DIR=%home%\python"
set "UV_NO_CONFIG=1"
set "UV_LINK_MODE=copy"
"%app%\uv.exe" venv -q --managed-python --python 3.13 "%app%\venv" || goto failed
"%app%\uv.exe" pip install -q --python "%app%\venv" --require-hashes --only-binary :all: --find-links "%app%\wheels" -r "%app%\requirements.txt" || goto failed
rmdir /s /q "%app%\cache" "%app%\wheels"
del /q "%app%\uv.zip" "%app%\bundle.tar.gz"
echo %version%>"%app%\ready"
rem The releases before this one; the data lies beside them and stays.
for /d %%d in ("%home%\app-*") do if /i not "%%~fd"=="%app%" rmdir /s /q "%%~fd"

:start
"%app%\venv\Scripts\python.exe" -m opencde.cli local --folder "%home%" %*
if not errorlevel 1 exit /b 0

:failed
echo.
echo Dataregium did not start; the lines above say why.
if not defined DATAREGIUM_NO_PAUSE pause
exit /b 1

rem Fetch %1 to %2 and hold it to the SHA-256 %3 before anything reads it.
:fetch
"%bin%\curl.exe" -fsSL --retry 3 -o "%~2" "%~1" || exit /b 1
"%bin%\certutil.exe" -hashfile "%~2" SHA256 | "%bin%\findstr.exe" /i /x "%~3" >nul && exit /b 0
del /q "%~2"
echo ERROR   %~1 is not the file this start file knows; nothing of it was used
exit /b 1

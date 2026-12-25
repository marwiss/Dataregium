@echo off
rem This file was generated with the assistance of an AI coding tool.
rem Dataregium @VERSION@ in Docker or Podman on this computer (Windows). It answers this computer alone.
rem   dataregium-containers.cmd          start it, and open it in the browser
rem   dataregium-containers.cmd stop     stop it; the data stays
setlocal EnableExtensions DisableDelayedExpansion
title Dataregium

set "version=@VERSION@"
set "bundle_sum=@SHA256@"
set "bundle=https://github.com/marwiss/Dataregium/releases/download/v%version%/dataregium-local-%version%.tar.gz"
if defined DATAREGIUM_BUNDLE set "bundle=%DATAREGIUM_BUNDLE%"
set "image=ghcr.io/marwiss/dataregium:%version%"
set "address=http://127.0.0.1:8000"
rem Windows' own programs, by their full names: another tar or curl may stand first on PATH.
set "bin=%SystemRoot%\System32"

set "engine=docker"
call :answers && goto found
set "engine=podman"
call :answers && goto found
echo ERROR   neither Docker nor Podman with Compose answers; install one of them, or start it, and run this again
goto failed

:found
set "home=%LOCALAPPDATA%\Dataregium"
if defined DATAREGIUM_HOME set "home=%DATAREGIUM_HOME%"
set "home=%home%\containers"
if not exist "%home%" mkdir "%home%" || goto failed
cd /d "%home%" || goto failed

if /i not "%~1"=="stop" goto start
if not exist .env echo ERROR   Dataregium has not been started here& goto failed
call %engine% compose stop || goto failed
exit /b 0

:start
set "had="
if exist version set /p had=<version
if "%had%"=="%version%" goto unpacked
"%bin%\curl.exe" -fsSL --retry 3 -o bundle.tar.gz "%bundle%" || goto failed
"%bin%\certutil.exe" -hashfile bundle.tar.gz SHA256 | "%bin%\findstr.exe" /i /x "%bundle_sum%" >nul || goto unknown
"%bin%\tar.exe" -xzf bundle.tar.gz docker || goto failed
del /q bundle.tar.gz
(echo %version%)>version

:unpacked
if exist .env goto settings
echo Fetching Dataregium %version%, the first time only ...
call %engine% run --rm --network none --entrypoint sh "%image%" -c "dataregium init --local --tier bim-gis --path /tmp/new >/dev/null && cat /tmp/new" >new.env || goto failed
rem A name of its own beside another Dataregium in the same Docker.
(echo COMPOSE_PROJECT_NAME=dataregium-local)>>new.env
move /y new.env .env >nul || goto failed

:settings
call %engine% compose up -d --no-build || goto failed
echo Waiting for the server ...
"%bin%\curl.exe" -fsS -o nul --retry 120 --retry-delay 1 --retry-all-errors "%address%/healthz" 2>nul || goto failed
if exist administrator-made goto made
call %engine% compose exec -T api dataregium user create admin --admin --project "My project" || goto failed
echo Write the password down: the user is admin, and the password is not shown again. My project is there to start in.
type nul >administrator-made
:made
echo Dataregium runs on %address% for this computer alone.
if not defined DATAREGIUM_NO_BROWSER start "" "%address%"
exit /b 0

:unknown
del /q bundle.tar.gz
echo ERROR   %bundle% is not the file this start file knows; nothing of it was used
:failed
echo.
echo Dataregium did not start; the lines above say why.
if not defined DATAREGIUM_NO_PAUSE pause
exit /b 1

:answers
call %engine% info >nul 2>nul || exit /b 1
call %engine% compose version >nul 2>nul || exit /b 1
exit /b 0

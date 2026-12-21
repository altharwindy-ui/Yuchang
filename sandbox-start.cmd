@echo off
setlocal
if /i not "%USERNAME%"=="WDAGUtilityAccount" exit /b 1
if not exist C:\YuchangKit\Yuchang.exe exit /b 1
if not exist "%LOCALAPPDATA%\Yuchang" mkdir "%LOCALAPPDATA%\Yuchang"
cd /d "%LOCALAPPDATA%\Yuchang" || exit /b 1
copy /y C:\YuchangKit\Yuchang.exe Yuchang.exe >nul || exit /b 1
start "" /wait Yuchang.exe --self-test
if errorlevel 1 (
    type selftest.log
    pause
    exit /b 1
)
set YUCHANG_NO_BROWSER=1
set YUCHANG_GUEST=1
start "" Yuchang.exe
echo [InternetShortcut]>"%USERPROFILE%\Desktop\Yuchang.url"
echo URL=http://127.0.0.1:18769/>>"%USERPROFILE%\Desktop\Yuchang.url"
start "" /D C:\PondGame C:\PondGame\PetitPlanet.exe -screen-fullscreen 0 -screen-width 1280 -screen-height 720

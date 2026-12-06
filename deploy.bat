@echo off
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0deploy.ps1" %*
set "ERR=%ERRORLEVEL%"
echo.
if "%ERR%"=="0" (
    echo Деплой завершено успішно.
) else (
    echo Деплой завершився з помилкою (код %ERR%).
)
pause
exit /b %ERR%

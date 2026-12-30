@echo off
setlocal
pushd "%~dp0"
echo Cierra las consultas de la Kria. Se recuperaran los perfiles de Qwen y Gemma.
python -X utf8 -u -m kria.switch tars
if errorlevel 1 (
    popd
    pause
    exit /b 1
)
call Probar-Kria.cmd %*
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%

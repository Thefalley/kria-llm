@echo off
setlocal
pushd "%~dp0"
echo Cierra las consultas de la Kria. El diseno BitNet sustituye temporalmente al de Qwen y Gemma.
echo Se comprueban los archivos, el reloj y los tokens de referencia antes de abrir OpenCode.
python -X utf8 -u -m kria.switch bitnet
if errorlevel 1 (
    popd
    pause
    exit /b 1
)
call Probar-Kria.cmd --model bitnet-2b-4t %*
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%

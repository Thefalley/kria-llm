@echo off
setlocal
pushd "%~dp0"
set "PYTHONUTF8=1"
echo Enviando una pregunta de OpenCode a la KV260. Evita otras consultas durante la prueba.
python -X utf8 -u -m kria.probe --model auto --ask "What is the capital of Spain? Reply with the city name only." --output 20 %*
set "RESULT=%ERRORLEVEL%"
if "%RESULT%"=="0" (
    echo Actividad FPGA verificada con ciclos de TARS o transferencias DMA de BitNet. Revisa la respuesta.
) else (
    echo No se ha podido confirmar una respuesta de la FPGA. Revisa el mensaje anterior.
)
popd
if not defined KRIA_NO_PAUSE pause
exit /b %RESULT%

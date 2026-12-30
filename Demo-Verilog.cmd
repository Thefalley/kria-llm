@echo off
setlocal
pushd "%~dp0"
set "PYTHONUTF8=1"
echo Cierra las otras consultas a la placa durante esta prueba.
python -u -m kria.demo_counter %*
set "RESULT=%ERRORLEVEL%"
popd
pause
exit /b %RESULT%

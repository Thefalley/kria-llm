@echo off
setlocal
pushd "%~dp0"
echo Kria KV260 - comprobando el servicio por Ethernet...
ssh.exe -T -o BatchMode=yes -o ConnectTimeout=8 kria "test -S /run/kria-opencode.sock && systemctl is-active --quiet kria-demo"
if errorlevel 1 (
    echo No se ha detectado el servicio. Para arrancarlo tras reiniciar la placa, consulta kria\README.md.
    pause
    popd
    exit /b 1
)
set "PYTHONUTF8=1"
set "PYTHON=..\opencode-kv260\host\Scripts\python.exe"
if not exist "%PYTHON%" set "PYTHON=python"
echo Elige un modelo de la placa en /models. Usa /new entre preguntas.
"%PYTHON%" -m kria.demo --ssh kria %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" pause
popd
exit /b %RESULT%

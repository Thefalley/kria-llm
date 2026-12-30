@echo off
setlocal
pushd "%~dp0"
set "PYTHONUTF8=1"
echo Arranque tras reiniciar la KV260. Usar solo con la FPGA dedicada a la demo.
ssh.exe -T -o BatchMode=yes -o ConnectTimeout=8 kria "systemctl is-active --quiet kria-demo"
if not errorlevel 1 (
    echo El servicio ya esta activo. Abre Probar-Kria.cmd.
    pause
    popd
    exit /b 0
)
echo Se reemplazara el diseno activo y se verificaran los modelos instalados. Puede tardar varios minutos.
python -m kria.control boot
set "RESULT=%ERRORLEVEL%"
if "%RESULT%"=="0" echo Ya puedes abrir Probar-Kria.cmd.
pause
popd
exit /b %RESULT%

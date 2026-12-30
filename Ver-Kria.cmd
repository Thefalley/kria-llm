@echo off
setlocal
echo Kria KV260 - Contadores del acelerador. Ctrl+C para salir.
ssh.exe -T -o BatchMode=yes -o ConnectTimeout=8 kria "journalctl -b -u kria-demo --no-pager -o cat -n 2 -f"
if errorlevel 1 pause

@echo off
setlocal
pushd "%~dp0"
python -X utf8 -m kria.present
if errorlevel 1 pause
popd

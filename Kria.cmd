@echo off
setlocal
pushd "%~dp0"
set "PYTHONUTF8=1"
set "PYTHON=..\opencode-kv260\host\Scripts\python.exe"
if not exist "%PYTHON%" set "PYTHON=python"
if /i "%~1"=="--golden" set "PYTHON=..\openTARS\.venv\Scripts\python.exe"
"%PYTHON%" -m kria.demo %*
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%

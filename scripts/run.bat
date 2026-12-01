@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\activate.bat" (
    echo No existe el entorno .venv. Crealo con: py -3 -m venv .venv
    exit /b 1
)
call ".venv\Scripts\activate.bat"
audiolibros %*
exit /b %ERRORLEVEL%

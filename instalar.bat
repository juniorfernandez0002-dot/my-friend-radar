@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 goto python_missing
py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)"
if errorlevel 1 goto python_missing
where node >nul 2>&1
if errorlevel 1 goto node_missing
node -e "process.exit(Number(process.versions.node.split('.')[0]) >= 20 ? 0 : 1)"
if errorlevel 1 goto node_missing
if not exist ".venv\Scripts\python.exe" (
 py -3 -m venv .venv
 if errorlevel 1 goto error
)
".venv\Scripts\python.exe" -m pip install -r requirements.lock.txt
if errorlevel 1 goto error
call npm.cmd ci --prefix whatsapp-bridge
if errorlevel 1 goto error
if not exist "outreach-config.json" copy /y "outreach-config.example.json" "outreach-config.json" >nul
if not exist "agents-config.json" copy /y "agents-config.example.json" "agents-config.json" >nul
echo.
echo Instalacion completada. Ejecuta iniciar.bat y luego iniciar-whatsapp.bat.
echo Selecciona Chile y vincula su numero desde el CRM.
echo Los envios empiezan pausados en una instalacion nueva.
if /i not "%~1"=="--no-pause" pause
exit /b 0
:python_missing
echo Instala Python 3.11 o superior desde https://www.python.org/downloads/windows/
goto error
:node_missing
echo Instala Node.js 20 o superior desde https://nodejs.org/
goto error
:error
echo No se completo la instalacion. Revisa el mensaje anterior.
if /i not "%~1"=="--no-pause" pause
exit /b 1

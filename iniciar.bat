@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 call instalar.bat --no-pause
 if errorlevel 1 goto error
)
echo My Friend Radar: http://127.0.0.1:8765
echo CRM: http://127.0.0.1:8765/crm
echo Deja esta ventana abierta. Ctrl+C para detener.
".venv\Scripts\python.exe" -m uvicorn app:app --host 127.0.0.1 --port 8765
if errorlevel 1 goto error
goto end
:error
echo No se pudo iniciar. Ejecuta instalar.bat y revisa los errores.
:end
pause

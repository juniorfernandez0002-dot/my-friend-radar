@echo off
cd /d "%~dp0"
if not exist "whatsapp-bridge\node_modules\@whiskeysockets\baileys\package.json" (
 echo Primero ejecuta instalar.bat.
 goto end
)
if not exist "data\bridge-token" (
 echo Primero inicia Radar con iniciar.bat y deja su ventana abierta.
 goto end
)
echo Deja esta ventana abierta para mantener la conexion de WhatsApp.
node whatsapp-bridge/bridge.mjs
:end
pause

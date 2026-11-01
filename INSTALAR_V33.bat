@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0INSTALAR_V33.ps1" -Destino "D:\tradingBot"
if errorlevel 1 (echo NO SE INSTALO. Revisa el mensaje anterior. & pause & exit /b 1)
echo La instalacion termino correctamente.
pause

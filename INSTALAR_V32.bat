@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0INSTALAR_V32.ps1" -Destino "D:\tradingBot"
if errorlevel 1 (echo Error: no se aplico la instalacion. & pause & exit /b 1)
pause

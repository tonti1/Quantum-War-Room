@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0INSTALAR_V34.ps1" -Destino "D:\tradingBot"
if errorlevel 1 (
  echo ERROR: instalacion NO completada. Consulta el mensaje anterior.
  pause
  exit /b 1
)
echo Instalacion completada.
pause

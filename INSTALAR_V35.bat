@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0INSTALAR_V35.ps1" -Destino "D:\tradingBot"
if errorlevel 1 (
  echo ERROR: No se aplico la actualizacion. Revisa el mensaje anterior.
  pause
  exit /b 1
)
echo Instalacion terminada. Abre VS Code y ejecuta pytest.
pause

@echo off
setlocal
set "QWR_DEST=D:\tradingBot"
if not exist "%QWR_DEST%\app.py" (
    echo ERROR: No encuentro %QWR_DEST%\app.py
    pause
    exit /b 1
)
echo Instalando el parche en %QWR_DEST% ...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0APLICAR_HOTFIX.ps1" -Destino "%QWR_DEST%"
if errorlevel 1 (
    echo ERROR al aplicar el parche. Copia el mensaje y compartelo.
    pause
    exit /b 1
)
echo.
echo Comprobando las dos pruebas actualizadas...
findstr /C:"screen_independent" "%QWR_DEST%\tests\test_loop_v23.py" >nul
if errorlevel 1 (
    echo ERROR: test_loop_v23.py no se actualizo.
    pause
    exit /b 1
)
findstr /C:"diagnostic_walkforward" "%QWR_DEST%\tests\test_v26_full.py" >nul
if errorlevel 1 (
    echo ERROR: test_v26_full.py no se actualizo.
    pause
    exit /b 1
)
echo OK: Ambos tests contienen las correcciones de V3.1.1.
echo.
echo Ahora abre VS Code y ejecuta:
echo    cd D:\tradingBot
echo    .\.venv\Scripts\python.exe -m pytest -q
pause

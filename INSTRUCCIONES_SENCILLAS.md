# Quantum War Room V3.1.1 - instalación sencilla

Esta versión del parche incluye **APLICAR_CORRECCION.bat** para evitar errores al copiar archivos.

1. Detén Streamlit (`Ctrl+C`) y cierra el trabajador si está ejecutándose.
2. Extrae **todo el ZIP** en una carpeta nueva (no lo ejecutes desde dentro del ZIP).
3. Haz doble clic en `APLICAR_CORRECCION.bat`.
4. Espera el mensaje: `OK: Ambos tests contienen las correcciones de V3.1.1.`
5. Desde la terminal de VS Code en `D:\tradingBot`, ejecuta ` .\.venv\Scripts\python.exe -m pytest -q `.

El instalador respalda archivos de código sustituidos. No modifica `.env`, `.venv`, `state.db`, `data`, `reports` ni Obsidian.

Si tu proyecto no está en `D:\tradingBot`, abre el `.bat` con Bloc de notas y cambia `QWR_DEST` a la ruta correcta antes de ejecutarlo.

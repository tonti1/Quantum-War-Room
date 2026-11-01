# Reparación Quantum War Room V3.1.1

Este parche es **solo para Quantum War Room V3.1**. Reemplaza `worker.py`, `pytest.ini`, `conftest.py` y las pruebas de la carpeta raíz `tests/`. **No modifica** los datos, estado SQLite, ajustes, informes ni Obsidian. Hace copia de seguridad de cada archivo de código sobrescrito.

## Cambios
- Sincroniza la suite de tests V3.1 completa (algunas instalaciones conservaban tests V3.0).
- Actualiza los dos tests heredados V3.0 que no contemplan la nueva admisión individual ni el WFA diagnóstico.
- Registra Monte Carlo como **omitido**, no como simulación `OK`, cuando la cartera fue descartada en TRAIN.
- Verifica que no se registre ejecución Monte Carlo para una variante descartada.

## Windows PowerShell
1. Detén Streamlit y cualquier worker (`Ctrl+C` en la terminal).
2. Descomprime el ZIP en una carpeta cualquiera.
3. Desde esa carpeta extraída, ejecuta:

```powershell
powershell -ExecutionPolicy Bypass -File .\APLICAR_HOTFIX.ps1 -Destino 'D:\tradingBot'
```

4. Ejecuta, uno por uno:

```powershell
cd D:\tradingBot
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m streamlit run app.py
```

El último paso inicia el servidor y queda ejecutándose hasta detenerlo. El parche conserva los archivos existentes en `backup_hotfix_v311_...`. Puede permanecer `tests/tests` de actualizaciones antiguas, ignorada por `pytest.ini`; evita copiar las pruebas dentro de otra carpeta `tests`.

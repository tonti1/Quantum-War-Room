# Instalar Quantum War Room V3.2 desde V3.1/V3.1.1 — Windows

1. **Detén Streamlit** (`Ctrl+C`), el trabajador Python y las misiones activas.
2. Realiza una copia de seguridad de `D:\tradingBot`, sobre todo `state.db`, `.env`, `ui_preferences.json`, `data/`, `reports/` y tu bóveda de Obsidian.
3. **Extrae** el ZIP V3.2 **fuera** de `D:\tradingBot` (por ejemplo en Descargas). No ejecutes el instalador dentro de la carpeta del proyecto.
4. Desde la carpeta extraída, haz doble clic en `INSTALAR_V32.bat`, o en PowerShell ejecuta:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\INSTALAR_V32.ps1 -Destino "D:\tradingBot"
   ```

   El script compara origen/destino, conserva los datos privados y realiza copia de los archivos de código reemplazados; sustituye **tests** de forma completa para evitar mezclar pruebas antiguas.
5. En VS Code, desde `D:\tradingBot`, ejecuta uno por uno:

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -m pytest -q
   .\.venv\Scripts\python.exe -m streamlit run app.py
   ```

6. En **Configuración → Investigación**, activa `Ventanas predeterminadas de varios regímenes` y `Optimizar riesgo por laboratorio`; guarda. Para una prueba inicial utiliza 1 intento, 1 llamada Gemini, M5 y el dataset NQ continuo seleccionado. No abras el holdout por curiosidad.
7. En el Centro de comando verifica el linaje del histórico, el prefiltro multirrégimen, los niveles de riesgo y la ficha de Strategy Vault.

**No edites ni publiques tu `.env`.** Una ejecución completa con Gemini real puede diferir de las pruebas locales con Gemini simulado.

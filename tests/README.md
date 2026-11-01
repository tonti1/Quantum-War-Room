# QUANTUM WAR ROOM V2.2 — FundingPips Zero, interfaz y reportes académicos

## Novedades

- **Corrección pytest:** se incluye `pytest.ini` para que `python -m pytest -q` ignore un posible `tests/tests` que se creó al copiar actualizaciones antiguas, y evita el conflicto de importación de módulos.
- **Zero por defecto en nuevas misiones:** FundingPips Zero $100K = Master directo, sin evaluación, 3% pérdida diaria y suelo trailing 5% aproximado. El motor evalúa pérdida flotante combinada del 1% con la información disponible a nivel OHLC. Si eliges 1 Step Flex, los experimentos anteriores mantienen su perfil original.
- **Monte Carlo para Zero:** muestra supervivencia aproximada, incumplimiento estimado y un filtro parcial de requisitos de retiro. **Ninguna cifra es la probabilidad válida de recibir un pago**; faltan reglas oficiales de noticias, picos intrabar, ideas de trading, consistencia exacta y calendario de retiros.
- **Gráficas compactas:** Monte Carlo en dos columnas (trayectorias + histograma), ~275 píxeles de alto. Curva de capital 225 píxeles y sin relleno hasta cero.
- **Obsidian en formato de working paper:** abstract, pregunta, hipótesis falsable, metodología, datos, costos, tabla comparativa, holdout, limitaciones, conclusión y anexos JSON. Se copian figuras SVG a la misma carpeta y quedan insertadas en el informe. **No son documentos publicados por SSRN.**
- **Sin IA local ni MT5:** conserva Gemini API, datasets Yahoo/comunitario o CSV subidos, SQLite y simulación Python.

## Instalación de actualización en D:\tradingBot

1. Detén Streamlit (`Ctrl+C`) y cualquier `worker.py` que siga abierto. Haz respaldo de `state.db` y, si están presentes, `state.db-wal` y `state.db-shm`.
2. Extrae este ZIP en una carpeta aparte. Copia los archivos del **interior** a `D:\tradingBot`, reemplazando código; copia también `pytest.ini` y `academic_charts.py`. No copies una segunda carpeta `tradingBot` dentro de `tradingBot`.
3. **Conserva** los existentes `.env`, `.venv`, `state.db`, `data/`, `reports/`, `logs/`. Al copiar pruebas, copia los archivos `.py` dentro de `tests/`, no la carpeta `tests/` dentro de otra `tests/`.
4. En la terminal de VS Code:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Si no quieres instalar todo el paquete, para corregir **sólo** el error de pruebas puedes ejecutar:

```powershell
.\.venv\Scripts\python.exe -m pytest tests --ignore=tests/tests --import-mode=importlib -q
```

Se recomienda **crear una misión nueva** con perfil `Zero`; los informes y reglas guardados en misiones antiguas permanecen tal como se calcularon (Flex) y no se convierten retroactivamente a Zero.

## Advertencias de validez

El backtest trabaja con velas OHLC y precios/costos supuestos, no con ticks y spreads reales del broker. El trailing Zero basado en máximos de equity **al cierre de vela** puede omitir picos intrabar; los cálculos de probabilidad no equivalen a supervivencia real. El modelo no verifica todas las reglas de la empresa ni reproduce los eventos restringidos de noticias. `NQ=F` (futuros) no es `NDX100` (CFD). La repetición de misiones sobre un mismo holdout puede sobreajustar resultados. El motor explora variantes de tres familias fijas y **todavía no inventa estrategias libres**. No se deben comprar cuentas basándose solamente en estos reportes.

**Reglas oficiales Zero:** https://help.fundingpips.com/hc/en-us/articles/34502157694865-FundingPips-Zero

---

## Parche V2.1.1 — SQLite `finished_at`

Esta revisión evita `sqlite3.OperationalError: duplicate column name: finished_at` cuando Streamlit y el trabajador migran la base de datos en paralelo, o cuando la columna preexistente usa mayúsculas distintas. Conserva `state.db`, `.env`, `.venv`, `data/` y `reports/`; **no borres ni reemplaces tu base de datos**.

**Instalación:** detén Streamlit (Ctrl+C) y cualquier `worker.py` que siga ejecutándose. Haz una copia de seguridad de `state.db` (y de `state.db-wal`/`state.db-shm` si existen). Descomprime el ZIP y copia los archivos `.py` y `tests/` sobre los archivos de `D:\tradingBot`. No copies una carpeta contenedora adicional dentro del proyecto.

**Comprobación:**

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Si SQLite vuelve a fallar, revisa si hay varias copias de `core.py` y comprueba que `D:\tradingBot\core.py` contiene `cols = {x['name'].casefold() ...}`.

---

# QUANTUM WAR ROOM V2.1 (histórico) — Observabilidad, estrategias y reportes

**Aviso:** Investigación experimental, **no** robot de ejecución. No abre MT5, no instala ni descarga pesos de modelos locales y **no** promete estrategias rentables. Tu CPU realiza backtests sobre un único dataframe, Gemini solo propone parámetros. La app usa 13 **roles**; 4 comparten una petición a Gemini por intento y los demás son módulos matemáticos deterministas, no 13 instancias LLM autónomas.

## Instalación Windows

1. Instala Python 3.11 o 3.12 desde python.org (marcar "Add Python to PATH").
2. Descomprime esta carpeta.
3. **Revoca la clave de API que aparecía en tu `app.py` anterior.** Genera una clave nueva en https://aistudio.google.com/apikey .
4. **Opción recomendada (VS Code):** abre la carpeta del proyecto, Terminal → Nueva terminal, ejecuta:

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   if (-not (Test-Path .env)) { Copy-Item .env.example .env }
   ```

   Abre `.env` en VS Code y pega la clave **NUEVA** en `GEMINI_API_KEY=...`. Después `Ctrl+Shift+P` → `Python: Select Interpreter` → `.venv\Scripts\python.exe`. Para lanzar:

   ```powershell
   .\.venv\Scripts\python.exe -m streamlit run app.py
   ```

   Como alternativa, haz doble clic en `INICIAR_WINDOWS.bat`; también prepara el entorno con Python 3.12.
5. Abre la dirección local que muestra Streamlit, normalmente http://localhost:8501 .
6. **Yahoo NQ=F automático viene preseleccionado.** Elige velas de 15m / 30d y presiona **INICIAR NUEVA MISIÓN**: el trabajador descargará Yahoo sin pedirte que abras MT5 ni que descargues el CSV manualmente. Las descargas se almacenan en `data/`; una copia de menos de 3 horas se reutiliza. Luego podrás cambiar a **Subir CSV OHLC** cuando descargues históricos de tu broker.
7. Al terminar, descarga el informe `.md` y el `.json` desde la pestaña Informe. También están en `reports/`.

Si ya tienes `.venv`, no lo recrees: ejecuta solo `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` y luego `.\.venv\Scripts\python.exe -m streamlit run app.py`. No sobrescribas tu `.env` existente.

## CSV esperado

```csv
datetime,Open,High,Low,Close,Volume
2026-09-01T13:30:00Z,23000,23020,22990,23010,1000
2026-09-01T13:45:00Z,23010,23025,23000,23018,1000
```

- Necesitas aproximadamente **>=1000 velas intradiarias** para ejecutar desarrollo (80%) y holdout (20%) con margen. Con menos se mostrará un error en el trabajador (no confundir con falta de conexión).
- Las fechas **deben** estar en UTC. Si tu CSV carece de zona horaria, la app lo **interpreta como UTC**; convierte antes de cargar si estaba en horario NY, México o broker.
- Se rechazan duplicados, OHLC corruptos, archivos insuficientes y frecuencia mediana superior a 30 minutos. Los huecos de mercado no se rellenan artificialmente.
- Yahoo NQ=F no es el CFD `NDX100` de FundingPips: no debes tratar resultados como un test fiable para esa cuenta. Yahoo restringe intradía a periodos recientes (hasta 60 días según intervalo).

## Funcionamiento

1. `app.py` crea la misión en `state.db` y abre `worker.py` como un proceso aparte; recargar la página no interrumpe la tarea. Si seleccionaste Yahoo, el trabajador primero descarga las velas y las guarda en CSV; si seleccionaste un archivo del broker, no se llama a Yahoo.
2. `worker.py` envía estadísticas agregadas SOLO del histórico de desarrollo y pide **una respuesta JSON Gemini por intento** para tres familias fijas: EMA tendencia, RSI reversión, ruptura de rango. Se validan los parámetros: Gemini **no** puede ejecutar código ni modificar el backtester.
3. Backtest de las tres estrategias simultáneamente, con balance único, límite de riesgo abierto conjunto y stops/targets evaluados sobre OHLC. Las señales se generan con la vela anterior y entran al open siguiente.
4. La app guarda cada ensayo, calcula prueba de costos x2 y Monte Carlo por bloques de días (estimación exploratoria). Selecciona candidato usando solo los primeros 80% de datos.
5. **Solo al terminar** consulta el holdout final (20%) para el candidato seleccionado. Si repites misiones usando el mismo archivo, ya no puedes considerar ese holdout intacto.
6. Genera JSON/Markdown y conserva eventos y progreso. Puedes pausar, reanudar y cerrar/reabrir Streamlit; la interfaz registra el tiempo por etapa.

## Controles y limitaciones importantes

- El perfil alternativo **1 Step Flex 100K** corresponde: +12% objetivo, -12% límite general, -2% o -3% diario según la compra. Las reglas son editables. **NO** incluye todas las reglas de noticias, riesgo por idea, payout, Master, inactividad o consistencia.
- Calcula peor equity intrabar de forma **aproximada conservadora** usando extremos OHLC, sin ticks reales. Puede exagerar un drawdown, y no puede resolver con certeza el orden intrabar de ticks, spreads dinámicos, requotes, swaps, ejecución ni cambios de condiciones. Un stop y target tocados en misma vela favorecen al stop.
- Costos, valor USD/punto por lote, lotaje y condiciones de mercado son **supuestos de usuario** hasta verificarse contra FundingPips; estos valores hacen que resultados NO sean aptos para decisiones de fondeo real.
- Monte Carlo remuestrea bloques de 3 días de PnL de **las tres estrategias en conjunto**. No prueba una probabilidad real de superar la cuenta, no modela la cuenta Master y su intervalo solo refleja muestreo condicional. El filtro inicial requiere actividad y resultado positivo en **cada una de las tres estrategias**, también bajo costos duplicados. Si no encuentra un candidato, presenta el mejor intento **exploratorio** sin validar.
- Los roles/hipótesis dependen de cuotas gratuitas reales de Gemini. Si API devuelve 429, el worker deja la misión pausada y la conserva en SQLite. Las peticiones fallidas se contabilizan en el límite local. El plan gratuito no garantiza disponibilidad.
- Esta versión NO realiza aprendizaje automático supervisado ni genera estrategias arbitrarias: explora **tres familias parametrizables**. No implementa ejecución de EAs, operaciones reales, vigilancia contínua de mercados ni optimización institucional completa.
- Procesos en segundo plano funcionan **mientras Windows esté despierto**. Pausa al fin de una etapa; no corta una petición en curso. Para parar realmente, pausa y espera la confirmación.

## Tests

```powershell
python -m pytest -q
```

## Siguiente iteración técnica

Conseguir históricos de NDX100 de calidad y especificaciones reales del contrato, mejorar simulación de ticks/spread variable/noticias y añadir pruebas walk-forward y una evaluación Master separada. Evita confiar en un resultado positivo de 30 días.

## Referencias oficiales

- [FundingPips 1 Step Flex](https://help.fundingpips.com/hc/en-us/articles/34501697434385-1-Step-Flex)
- [Instrumentos ofrecidos](https://help.fundingpips.com/hc/en-us/articles/44390730743825-Get-Started)
- [Gemini API Models](https://ai.google.dev/gemini-api/docs/models)
- [Límites y precios Gemini](https://ai.google.dev/gemini-api/docs/pricing)
- [Restricciones intradía yfinance](https://ranaroussi.github.io/yfinance/reference/yfinance.price_history.html)

## Si VS Code muestra import could not be resolved

Son avisos del intérprete de Python seleccionado. Usa Python 3.12 y el `.venv` de este proyecto (`Ctrl+Shift+P` → `Python: Select Interpreter` → `.venv\Scripts\python.exe`). Instala dependencias con ` .\.venv\Scripts\python.exe -m pip install -r requirements.txt `. **`.env` es el archivo de secretos; `.venv` es la carpeta de dependencias.** No los confundas.

## Cambios V2.1 — gráficos, informes y Obsidian

- **Cronómetro corregido**: al concluir o producirse un error, `finished_at` congela el tiempo. SQLite agrega la columna automáticamente si tienes una base anterior.
- **Visualización Monte Carlo**: hasta 40 trayectorias simuladas, distribución de capital final, probabilidad exploratoria de evaluación e incumplimiento. Además calcula un **proxy** independiente (no retirada real) para Flex Master de alcanzar +1% después de 10 sesiones de Master (hito de investigación, NO criterio oficial de cobro), reiniciando capital tras la evaluación. No modela news, payouts, retiros ni reglas completas de Master.
- **Tres informes Markdown individuales** con el mecanismo de cada hipótesis, condiciones para refutarla, parámetros, métricas individuales en desarrollo/holdout y costos duplicados. Las estadísticas comparten capital, NO son resultados independientes.
- **Exportación automática opcional a Obsidian**: agrega a `.env` la variable `OBSIDIAN_VAULT_PATH=D:\\Obsidian\\MiVault` con tu ruta auténtica, y el worker copiará a `Quantum War Room/<id_mision>/` el reporte general, tres hipótesis y JSON. Sin configurar variable, se guardan en `reports/` y puedes descargarlos desde la interfaz.
- **Histórico más largo sin MT5**: desde la barra lateral puedes subir varios CSV de 5/15/30min, ordenados y consolidados (se rechazan duplicados con valores distintos). La descarga Yahoo permite 60d, no más: no puede generar años anteriores retroactivamente. Como fuente de investigación para contrastar, hay [NQ comunitario 2024–2026](https://github.com/kfccolonel1/BARS); su procedencia, rollovers, permisos y licencias requieren validación independiente; no son precios del CFD de FundingPips.
- **Historial por agente**: fecha, últimos eventos y duración por etapa, incluso cuando el agente procesó demasiado rápido para observarlo en vivo.
- **Intentos**: hasta 100 por misión, siempre limitados por Gemini y por la cuota configurada; completar un presupuesto no garantiza encontrar estrategia rentable. El motor continúa explorando tres familias fijas (todavía no crea algoritmos nuevos).

### Atención con cuentas 1 Step

Esta versión simula como objetivo de trabajo **FundingPips 1 Step Flex**, no **FundingPips Labs Starter Edition**, que tiene objetivo de 5%, pérdida diaria 1%, trailing EOD 3%, seis meses y **no permite EAs** según sus reglas publicadas. No debes usar este simulador Flex para ese otro producto. Confirma siempre el nombre preciso de la cuenta antes de tomar una decisión sobre fondeo.

### Reinstalar V2.1 sobre tu versión anterior

Detén Streamlit, copia los archivos `.py`, `.md` y `tests/` del ZIP sin borrar `.env`, `.venv`, `state.db`, `data/`, `reports/`, ejecuta:

```powershell
.\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt
.\\.venv\\Scripts\\python.exe -m pytest -q
.\\.venv\\Scripts\\python.exe -m streamlit run app.py
```

No ejecutarás ninguna IA local ni MetaTrader 5. Para histórico extenso se requiere CPU y RAM para el backtest, pero no cargas de modelos IA.

### Descarga comunitaria automática (experimental)

Nueva fuente opcional en la barra lateral: **Histórico NQ comunitario 2024–2026**. Descarga mediante HTTPS el archivo público de 1min disponible en [kfccolonel1/BARS](https://github.com/kfccolonel1/BARS), comprueba OHLC, agrega a 15min y guarda una caché de 14 días. El primer archivo comprimido puede tardar y utilizar más RAM que Yahoo. No necesita MT5, tarjeta o modelos IA locales.

**Advertencia:** fuente independiente NO auditada; mezcla proveedores, incluye saltos de vencimiento en una serie continua sin ajustar y puede tener licencias o condiciones de origen distintas. No proporciona tick bid/ask, spreads históricos ni el CFD NDX100. Su propósito es ampliar el análisis exploratorio de 30/60 días, NO sustituir datos del broker validados antes de operar. La descarga automática no se ha probado en Internet desde el entorno de desarrollo: si el enlace o contenido cambian, importará CSV manual del broker o una fuente autorizada.

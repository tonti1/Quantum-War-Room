# Quantum War Room V5 — informe de implementación

Fecha: 2026-11-18. Rama: codex/v5-scientific-contract. Base: PR #10 sin fusionar.
Revisión de código: 19dd886. No se ejecutó Gemini real ni trading; holdout cerrado.

## Capacidades implementadas

| Componente | Implementación y alcance |
|---|---|
| Contrato científico | ScientificProposal V5 estricto; Python compila la política financiera. No inventa ciencia faltante. |
| Motor genérico | IDs STR por hipótesis; hasta 16 estrategias; mismo ejecutor de fills, costos, riesgo y contabilidad. Compatibilidad legacy conservada. |
| DSL | Registro de firmas, dominios y ventanas; entropía causal y fórmula no lineal. Operadores desconocidos quedan pendientes y no ejecutables. |
| Política | ROBUST_EDGE_FIRST 60/25/15 configurable, redondeo explícito, prioridades prerregistradas, presupuesto y claims transaccionales por dataset. |
| Investigación académica | SSRN/Crossref, arXiv y OpenAlex; búsqueda acotada y caché. PDF automático solo arXiv versionado; otros PDFs requieren acceso e identidad atestados. |
| Revisión Gemini | Una respuesta puede aportar cita exacta, interpretación y propuesta. Python valida cita y DSL antes de archivar. Interpretación marcada no verificada, sin puntuación automática. |
| Rúbrica | 25/25/20/20/10 puntos, evidencia por categoría, ausentes desconocidos con cero puntos; umbrales de prioridad configurables. No certifica conclusiones ni réplica. |
| Supervisor | A/B originales, C extrapolación documentada; búsqueda opcional por consultas congeladas. Rechazos continúan; corrupción detiene; cuotas, pausas y checkpoints existentes conservados. |
| Validación | TRAIN y optimización anidada existentes; PF >=1.20, DD 4%, costos, sensibilidad, incertidumbre y multiplicidad sin rebajarlos. |
| Períodos publicados | Se registra solapamiento con TRAIN; las nuevas campañas V5 bloquean evidencia forward favorable si el período del paper es solapado o desconocido. No se envía ese resultado al generador. |
| CLI | create/start/status/pause/resume/cancel/quota/export, contratos V5 y acciones paper; JSON UTF-8 con BOM compatible con Windows. |

La cola conserva los planes V5 anteriores sin habilitar nuevas búsquedas ni cambiar
su orden/hash. Una modificación real de la política exige intervención. Los
presupuestos se comparten por dataset dentro del ledger de trabajo: no crear
workspaces nuevos para reiniciar búsquedas. Los workspaces no coordinados no
constituyen por sí solos un registro científico global.

## Causas corregidas

El validador anterior exigía trend/reversion/breakout incluso para una sola
hipótesis científica. La regresión reproduce Falta trend; V5 separa ciencia y
especificación financiera. No se reconstruyó una respuesta real no conservada.
Los rechazos incluyen ruta, operador, versión, hash y estado. Los 429/503 tipados
mantienen reintentos acotados; resultados desconocidos no se reenvían.
También se corrigieron lectura potencial de dotenv durante colección pytest,
clasificación de caché bibliográfica corrupta y aceptación de planes incompletos.

## Evidencia ejecutada

| Prueba | Resultado |
|---|---|
| Suite Fase 1 | 247 passed, 1 skipped; 1310.99 s |
| Suite motor genérico | 251 passed, 1 skipped; 1401.33 s |
| Suite entropía | 258 passed, 1 skipped; 1517.47 s |
| Suite política | 261 passed, 1 skipped; 1416.96 s |
| Integración académica/autónoma focalizada | 45 passed; 389.27 s |
| BOM y planes anteriores | 2 passed; 3.75 s |
| Caché/archivo corruptos | 4 passed; 6.17 s |
| Plan corrupto/compatibilidad | 4 passed; 4.85 s |
| Suite final 19dd886 | 282 passed, 1 skipped, 0 failed; 1607.94 s; audit/v5-verified-full.txt |
| CI del SHA publicado | Consultar evidencia del SHA exacto en el PR; se verifica después del push |

Las suites audit/v5-release-full.txt y audit/v5-release-final-full.txt se
interrumpieron para corregir integridad: NO cuentan como aprobadas. La omisión
local anterior fue reportlab.pdfgen ausente; CI instala reportlab. Persisten avisos
NumPy/Pandas de unidades temporales, no ocultados.

Demo A/B/C: CAM-635ed1e36afa, pausa tras uno y reanudación a tres, replay exacto,
fuente C sintética explícita y cero API real. La integración de política prueba
A/C/B con proporción de demo 34/0/66; no cambia el valor predeterminado 60/25/15.

Demo final con fuente real: audit/v5-verified-paper-demo, job 271f697dbf00;
36 backtests sintéticos, una respuesta Gemini simulada, replay exacto de
operaciones/PnL/DD/PF/resultado completo y holdout sin evaluar. Hipótesis rechazada:
PF base 0.381, estrés 0.169; PnL negativo y controles de robustez incumplidos.

La fuente es [Time series momentum](https://doi.org/10.1016/j.jfineco.2011.11.003),
con copia pública en [Yale](https://fairmodel.econ.yale.edu/ec439/mosk.pdf).
Solo se examinaron pasajes seleccionados. La demo es una hipótesis intradiaria
derivada, no réplica del método mensual ni de sus resultados. Se descargaron una
metadata Crossref y un PDF público para esa verificación; no se usó Gemini real.
PDF, texto, datos, SQLite y bundles permanecen fuera de Git.

## Ejecución Windows

Desde D:\tradingBot, siempre con un destino nuevo:

```powershell
.\.venv\Scripts\python.exe demo_scientific_labs.py --demo audit/demo-v5-nueva --scientific-contract
.\.venv\Scripts\python.exe demo_paper_v5.py --demo audit/demo-paper-nueva --metadata audit/v5-paper-source/metadata.json --pdf audit/v5-paper-source/paper.pdf --attest-source-identity
```

El segundo comando reutiliza archivos públicos verificados presentes en esta PC;
no los descarga ni consume API. Otro equipo debe aportar metadata y PDF legales
correspondientes y verificar su identidad. La extracción emitió avisos de fuentes
PDF opcionales; no se transcribieron ecuaciones ilegibles como verificadas.

Para investigar con el supervisor existente, crear una campaña mediante
`research_cli.py create --scientific-contract --research-plan research_plan_v5.example.json`,
indicando workspace, fuente y presupuestos. El ejemplo habilita consultas públicas
acotadas; para una ejecución totalmente offline usar fuentes ya archivadas y
quitar academic_searches. El transporte real requiere además modelo/límites
verificados y --allow-real-api en start; no se ha autorizado su ejecución aquí.

Una acción académica explícita usa:

```powershell
.\.venv\Scripts\python.exe research_cli.py paper --workspace RUTA_WORKSPACE --paper-request RUTA_SOLICITUD_JSON
```

Acciones: search, import, attach, review, assess y overlap. No consumen Gemini.
Los formatos exactos están en ARQUITECTURA_INVESTIGADOR.md.

## Límites y condiciones pendientes

- Suite final aprobada. La evidencia de CI del SHA publicado se adjunta al PR.
- Smoke CAM-bb02903dab73 preparado, EN_COLA, cero solicitudes; requiere autorización nueva y cuota disponible.
- No se garantiza una hipótesis válida en un solo envío ni una estrategia rentable.
- Texto completo disponible no implica lectura completa. El modelo ve un fragmento
  acotado; la interpretación, puntuación y revisión por pares no se certifican automáticamente.
- SSRN/OpenAlex pueden aportar solo metadata o denegar acceso. No se eluden restricciones
  ni se añade un servicio de pago. La API de OpenAlex se consulta sin credenciales;
  si no lo permite, la fuente queda no disponible.
- El DSL es extensible pero deliberadamente limitado a operadores auditados. No
  implementa automáticamente toda ecuación o disciplina propuesta por Gemini.
- Copias parametrizadas no prueban independencia. La cartera sigue requiriendo
  tres candidatas con evidencia suficiente; esta demo no produjo ninguna.
- OHLC no reproduce ticks, liquidez, colas, rollover ni fills reales. No hay órdenes reales.
- Replay exige código y versiones archivadas compatibles. No se sobrescriben
  manifiestos antiguos para adaptarlos a una versión nueva.

## Smoke preparado, NO ejecutado

Workspace nuevo: audit/smoke-v5-01. Conserva copia del ledger anterior; sus archivos
originales no cambiaron. Una solicitud como máximo y cero reintentos. Los límites
locales previamente verificados son 1 RPM / 3 RPD; no se reconsultó la cuota actual
del proveedor. No se leyó ninguna clave. El entorno deberá configurarse fuera del
repositorio. Solo después de autorización nueva:

```powershell
.\.venv\Scripts\python.exe research_cli.py start --workspace audit/smoke-v5-01 --campaign CAM-bb02903dab73 --allow-real-api
```

Consulta sin llamada Gemini:

```powershell
.\.venv\Scripts\python.exe research_cli.py status --workspace audit/smoke-v5-01 --campaign CAM-bb02903dab73
.\.venv\Scripts\python.exe research_cli.py export --workspace audit/smoke-v5-01 --campaign CAM-bb02903dab73
```

Preservación: 368 archivos originales comparados por SHA, cero cambios
(audit/v5-release-preservation.json). Suite final: 26,564 avisos, principalmente
de deprecación NumPy/Pandas; no se ocultaron ni equivalen a fallos.

# Data Auditor + Statistical Validator — informe de entrega

Fecha: 2026-11-22. Rama: codex/data-auditor-statistical-validator, basada en V5 / PR #11.
Estado de alcance: PARTIALLY_VERIFIED para investigación real; implementación local verificada con suite completa. No se fusiona main. Código: 2051450. Las limitaciones externas de procedencia/calendario y Gemini real se detallan abajo.

## Arquitectura y cambios

- `data_auditor.py`: adaptador CSV/MT5 TSV que conserva orden, duplicados, nulos y volumen de ticks separado de volumen real. Auditoría temporal/OHLC/costos/procedencia, calendario configurable, DST, anomalías robustas, hash y reportes.
- `statistical_validator.py`: contrato prerregistrado, AST existente, eventos con entrada en siguiente Open y salida Open a horizontes fijos. Selección de eventos no solapados antes de observar retornos. Expectativa neta, estrés de costos, benchmark incondicional, efecto, ACF, tamaño efectivo aproximado, intervalos y bootstrap conjunto por bloques temporales; multiplicidad conservadora.
- `science_service.py`: utiliza durable_checkpoints y lab_runtime existentes. Caché por datos/configuración, registro transaccional, deduplicación, política fija por dataset, estados, reanudación, informes JSON/Markdown y verificación de versión/archivos. Sin migraciones modificadas.
- `science_page.py`: las dos secciones Streamlit usan un trabajador en segundo plano; estado, resultados y controles persistentes. Los cálculos no se ejecutan en el hilo principal.
- `science_cli.py`: auditoría y estudios locales en un workspace separado, sin Gemini ni dotenv.
- `discovery_v4.py`: auditoría del TRAIN crudo antes del normalizador; estudio antes de optimize. Solo PROMISING permite pasar al optimizador existente; los rechazos se guardan y la campaña continúa. PF, DD, walk-forward, Monte Carlo y holdout conservan sus controles anteriores.
- `research_registry.py`: guarda el resumen estadístico dentro de la evidencia TRAIN del candidato en Strategy Vault. La memoria del investigador recibe los motivos TRAIN mediante el flujo existente.
- `research_cli.py` / `campaign_page.py`: activación prerregistrada del filtro para campañas nuevas. No se cambia la política de campañas ya iniciadas.

No se instaló FreeLLMAPI ni se modificó el proveedor Gemini. No se ejecutan órdenes reales.

## Decisiones metodológicas

Los horizontes son barras, no minutos inferidos: la frecuencia auditada y los timestamps de cada entrada/salida quedan registrados. La señal utiliza únicamente la barra actual/pasadas; los retornos posteriores son etiquetas, no variables del generador. Se purgan eventos cuya salida cruza el límite del tramo y se aplica embargo inicial configurable.

El bootstrap conjunto remuestrea bloques de días calendario (incluidos días sin eventos) con sumas y conteos de eventos/control. Así incorpora incertidumbre del benchmark y dependencia temporal. Las descripciones de distribución y ACF se calculan sobre eventos cronológicos. `block_sessions` controla el mínimo de días del bootstrap conjunto; el informe declara la longitud efectiva utilizada.

La promoción requiere expectativa neta positiva, costos duplicados positivos, límites inferiores positivos y superioridad al benchmark con alfa dividido por el presupuesto prerregistrado de hipótesis × horizontes × direcciones. Si la resolución Monte Carlo no permite ese umbral, el resultado es INCONCLUSIVE. No se rebajan criterios para aprobar.

BY se publica como corrección FDR de la familia y como snapshot acumulativo del registro. BH está disponible para familias con dependencia positiva justificable. El snapshot no convierte retrospectivamente rechazos en promociones; la decisión secuencial usa el presupuesto fijo. No se calcula DSR/PBO sin un panel apropiado.

TRAIN y VALIDATION son compartimentos distintos. VALIDATION exige el identificador de un resultado TRAIN PROMISING, mismo contrato matemático/costos/criterios/parámetros y fechas posteriores. El registro impide reutilizar sus fechas como TRAIN para el mismo activo, incluso cambiando el hash. FINAL_HOLDOUT se rechaza: no se abre desde estos módulos.

## Datos y calendario

No hay calendario oficial implícito. El JSON puede definir timezone, weekly (día 0=lunes, hora inicial/final), holidays y overrides. Los cierres se excluyen de los huecos; las ventanas nocturnas cruzan al día siguiente. Sin calendario hay advertencia de huecos no clasificados, no una conversión inventada.

Metadatos no disponibles (CFD/futuro, tick value, rollover, bid/ask, volumen real, comisiones) se muestran como desconocidos. OHLCV M1 no acredita order flow: una hipótesis que lo requiere es incompatible. Saltos extremos/volatilidad/precios congelados requieren revisión y no se declaran automáticamente errores o noticias falsas. Los ejemplos no constituyen calendarios oficiales.

Los originales nunca se rellenan, deduplican ni sobrescriben por el auditor. Para proteger memoria, los detalles mostrados tienen un tope documentado, pero los conteos abarcan todo el dataset suministrado.

## Comandos Windows

Desde D:\tradingBot, demo aislada, destino nuevo:

```powershell
.\.venv\Scripts\python.exe demo_data_statistical.py --output audit/demo-data-statistical-nueva
```

Auditoría local de un archivo que contenga exclusivamente TRAIN:

```powershell
.\.venv\Scripts\python.exe science_cli.py audit --workspace audit/mi-auditoria --dataset RUTA_TRAIN.csv --audit-config CONFIG_AUDITORIA.json
.\.venv\Scripts\python.exe science_cli.py study --workspace audit/mi-estudio --dataset RUTA_TRAIN.csv --contract HIPOTESIS.json --audit-config CONFIG_AUDITORIA.json
.\.venv\Scripts\python.exe science_cli.py status --workspace audit/mi-estudio
.\.venv\Scripts\python.exe science_cli.py resume --workspace audit/mi-estudio --experiment ID
```

El contrato completo queda archivado en cada resultado. También puede construirse en Python con `statistical_validator.default_contract(formula, frame, hypothesis, cfg)` antes de llamar `science_service.run`. No se completan fuentes académicas ni se inventan metadatos del instrumento.

Para campañas nuevas del CLI existente, añadir `--scientific-contract --statistical-config statistical_config.example.json` a create. Los otros argumentos de fuente, presupuesto y transporte siguen siendo los existentes. Activar estos filtros no autoriza llamadas reales. En Streamlit, usar Data Auditor / Statistical Validator o la opción de prevalidación al crear una campaña científica.

Los resultados locales se guardan en scientific_artifacts junto al SQLite del workspace. Incluyen todos los eventos en JSON, informe Markdown, contrato, decisiones, régimen, costos y el identificador de auditoría. No se publican estos artefactos privados en Git.

## Verificación

Verificado antes de la suite final: 21 pruebas nuevas aprobadas (69.88 s); la suite final contiene 22 pruebas nuevas y pasó íntegramente salvo la omisión PDF preexistente. La suite final también incluye la comprobación de los estados Streamlit después del recorrido completo y la regresión de duplicados antes de generar propuestas.

Demo final `audit/data-statistical-demo-final`: job 313c513bd1d3, una llamada SDK simulada, cero reales, 40 backtests, decisión estadística PROMISING en datos con ventaja artificial introducida; replay exacto y reanudación sin duplicados. Dos auditorías cacheadas (datos crudos y configuración de costos del estudio). No es evidencia de ventaja en mercado real.

Histórico `audit/data-statistical-real-prefix-02/SUMMARY.json`: 389,668 barras del TRAIN ya archivado auditadas; 30,000 barras iniciales estudiadas sin ajuste posterior. PASS_WITH_WARNINGS por calendario/procedencia no verificados, 41,955 registros de volumen ausente/inválido opcional, 25 retornos extremos a revisar y 390 alertas de volatilidad. El volumen opcional no bloquea esta hipótesis OHLC; sí bloquea hipótesis que lo requieren.

Resultado real: REJECTED. Horizonte de una barra, 9,864 eventos long / 9,580 short, 28 sesiones. Expectativa neta −19.7374 / −19.6728 USD por contrato-evento. IC de la media neta ajustado: [−21.7862, −18.2973] / [−22.1618, −16.6697]. P de superioridad al benchmark 0.328 / 0.365; BY q 0.5475 para ambas. Costos de estrés: −39.7374 / −39.6728 USD. Son eventos, no PF ni PnL de cartera. Escenario de costos fijo de 20 USD roundtrip, no estimación certificada de broker. El SHA del archivo fuente permaneció intacto; no se leyó el holdout ni se consultó Gemini.

Comandos realmente ejecutados:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_data_statistical.py --basetemp RUTA_TEMPORAL_NUEVA
.\.venv\Scripts\python.exe demo_data_statistical.py --output audit/data-statistical-demo-final
.\.venv\Scripts\python.exe audit/run_data_statistical_real.py
.\.venv\Scripts\python.exe -m pytest -q -ra --basetemp RUTA_TEMPORAL_NUEVA
```

Los comandos pytest se ejecutaron con TEMP/TMP dentro de carpetas nuevas audit/. Suite completa final: **304 passed, 1 skipped, 0 failed**, 1313.34 s (21:53), 26,619 avisos. Log: audit/science-full.txt. La omisión es reportlab.pdfgen no instalado localmente; CI instala reportlab. La evidencia Windows/Linux del SHA publicado se adjunta al PR. Las pruebas iniciales detectaron y corrigieron orden de serialización al reanudar; una expectativa de BY en una prueba nueva se corrigió a la fórmula analítica, sin modificar el algoritmo para producir aprobaciones.

## Límites científicos

PROMISING solo permite continuar investigando: no es rentabilidad ni evidencia independiente. Se mantiene la resolución M1/OHLC y sus limitaciones de liquidez, fills y rollover. El bootstrap supone suficiente historia y dependencia de alcance acotado; regímenes y tamaño efectivo son diagnósticos, no garantías.

Los calendarios y metadatos del broker deben proceder de una fuente verificable/configuración explícita. Ninguna prueba sintética confirma las condiciones de ejecución de NQ real. El ledger se comparte por dataset dentro de la base de trabajo; workspaces independientes no forman automáticamente un registro mundial coordinado.

La evaluación final del holdout permanece intencionadamente inaccesible desde el descubridor. La prueba real de Gemini no forma parte de esta suite: todos los transportes de prueba están simulados.

## Referencias de método

La corrección BY y su factor armónico se contrastaron con la [documentación oficial de R p.adjust](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/p.adjust.html) y la [implementación pública de statsmodels](https://www.statsmodels.org/stable/_modules/statsmodels/stats/multitest.html). No se añadió ninguna dependencia. El ajuste no corrige p-values inválidos: la validez del bootstrap mantiene sus supuestos y limitaciones explícitos.

## Estado y límites de entrega

La implementación y el recorrido sintético con SDK simulado, backtester real, persistencia, replay y Streamlit están verificados. La prueba NQ es una evaluación bajo costos declarados y procedencia incompleta; no certifica que sea futuro CME en vez de CFD, volumen institucional, rollover correcto o fills reales. No existe una candidata real prometedora en esta prueba.

No se realizó una llamada real a Gemini: las instrucciones vigentes prohíben consumir cuota en las pruebas y no se habilitó el smoke pendiente. No se instaló ningún proveedor ni dependencia nueva. La publicación mantiene el PR en borrador sobre V5 sin fusionar dependencias.

Para repetir pytest con temporales aislados (PowerShell, desde D:\tradingBot):

```powershell
$testTemp = Join-Path (Get-Location) ('audit/science-check-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $testTemp | Out-Null
$env:TEMP = $testTemp
$env:TMP = $testTemp
.\.venv\Scripts\python.exe -m pytest -q -ra --basetemp "$testTemp/pytest"
```

Recuperación adicional comprobada desde un proceso nuevo: science_cli.py status
y resume sobre el estudio ea87eb18356e3c7f9f8b5f2359f708a25433f7d34c83d3bd9730f2581767faed
de audit/data-statistical-demo-final devolvieron COMPLETED / PROMISING.
Se conservan 40 backtests y un resultado estadístico: no se repitió el cálculo.
Preservación final: 368 archivos originales comparados por SHA, cero cambios
(audit/data-statistical-preservation.json).

Comprobacion adicional posterior, sin cambios de codigo: test_populated_data_auditor_page, 1 passed en 13.50 s. Verifica el informe guardado y el grafico de cobertura en Streamlit. La suite completa local anterior conserva sus 304 passed; CI ejecuta tambien esta regresion adicional.

Revision final de contratos (2051450): volumen real declarado exige tambien
una columna de volumen real disponible; los costos desconocidos no se convierten
en cero. Se versiono la cache a v2 para no reutilizar auditorias obsoletas.
24 pruebas focalizadas aprobadas (71.47 s). Suite completa final y nueva demo
en ejecucion, con codigo congelado; esta seccion se cierra con sus resultados.

## Cierre final, 2026-11-22

Codigo final 2051450: **306 passed, 1 skipped, 0 failed** en 1390.09 s
(23:10), 26623 avisos. Log audit/science-v2-full.txt. La omision local
preexistente es reportlab.pdfgen; CI instala reportlab. Los resultados anteriores
del documento son verificaciones intermedias, no el total final.

Demo final actualizada: audit/data-statistical-demo-v2, job e28daa29128e;
40 backtests, una respuesta SDK simulada, cero llamadas reales, decision
PROMISING exclusivamente sintetica, dos auditorias, replay exacto, recuperacion
sin duplicados y holdout cerrado. El estudio historico REJECTED se conserva
sin repetirse ni usarse para cambiar parametros.

PR en borrador: https://github.com/tonti1/Quantum-War-Room/pull/12 .
La evidencia Windows/Linux del SHA exacto final se adjunta al cuerpo del PR.
No se fusiona el PR ni sus dependencias.

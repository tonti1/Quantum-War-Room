# Data Auditor + Statistical Validator â€” informe de entrega

Fecha: 2026-11-21. Rama: codex/data-auditor-statistical-validator, basada en V5 / PR #11.
Estado de alcance: PARTIALLY_VERIFIED para investigaciÃ³n real; implementaciÃ³n local verificada con suite completa. No se fusiona main. CÃ³digo: 123f4d2. Las limitaciones externas de procedencia/calendario y Gemini real se detallan abajo.

## Arquitectura y cambios

- `data_auditor.py`: adaptador CSV/MT5 TSV que conserva orden, duplicados, nulos y volumen de ticks separado de volumen real. AuditorÃ­a temporal/OHLC/costos/procedencia, calendario configurable, DST, anomalÃ­as robustas, hash y reportes.
- `statistical_validator.py`: contrato prerregistrado, AST existente, eventos con entrada en siguiente Open y salida Open a horizontes fijos. SelecciÃ³n de eventos no solapados antes de observar retornos. Expectativa neta, estrÃ©s de costos, benchmark incondicional, efecto, ACF, tamaÃ±o efectivo aproximado, intervalos y bootstrap conjunto por bloques temporales; multiplicidad conservadora.
- `science_service.py`: utiliza durable_checkpoints y lab_runtime existentes. CachÃ© por datos/configuraciÃ³n, registro transaccional, deduplicaciÃ³n, polÃ­tica fija por dataset, estados, reanudaciÃ³n, informes JSON/Markdown y verificaciÃ³n de versiÃ³n/archivos. Sin migraciones modificadas.
- `science_page.py`: las dos secciones Streamlit usan un trabajador en segundo plano; estado, resultados y controles persistentes. Los cÃ¡lculos no se ejecutan en el hilo principal.
- `science_cli.py`: auditorÃ­a y estudios locales en un workspace separado, sin Gemini ni dotenv.
- `discovery_v4.py`: auditorÃ­a del TRAIN crudo antes del normalizador; estudio antes de optimize. Solo PROMISING permite pasar al optimizador existente; los rechazos se guardan y la campaÃ±a continÃºa. PF, DD, walk-forward, Monte Carlo y holdout conservan sus controles anteriores.
- `research_registry.py`: guarda el resumen estadÃ­stico dentro de la evidencia TRAIN del candidato en Strategy Vault. La memoria del investigador recibe los motivos TRAIN mediante el flujo existente.
- `research_cli.py` / `campaign_page.py`: activaciÃ³n prerregistrada del filtro para campaÃ±as nuevas. No se cambia la polÃ­tica de campaÃ±as ya iniciadas.

No se instalÃ³ FreeLLMAPI ni se modificÃ³ el proveedor Gemini. No se ejecutan Ã³rdenes reales.

## Decisiones metodolÃ³gicas

Los horizontes son barras, no minutos inferidos: la frecuencia auditada y los timestamps de cada entrada/salida quedan registrados. La seÃ±al utiliza Ãºnicamente la barra actual/pasadas; los retornos posteriores son etiquetas, no variables del generador. Se purgan eventos cuya salida cruza el lÃ­mite del tramo y se aplica embargo inicial configurable.

El bootstrap conjunto remuestrea bloques de dÃ­as calendario (incluidos dÃ­as sin eventos) con sumas y conteos de eventos/control. AsÃ­ incorpora incertidumbre del benchmark y dependencia temporal. Las descripciones de distribuciÃ³n y ACF se calculan sobre eventos cronolÃ³gicos. `block_sessions` controla el mÃ­nimo de dÃ­as del bootstrap conjunto; el informe declara la longitud efectiva utilizada.

La promociÃ³n requiere expectativa neta positiva, costos duplicados positivos, lÃ­mites inferiores positivos y superioridad al benchmark con alfa dividido por el presupuesto prerregistrado de hipÃ³tesis Ã— horizontes Ã— direcciones. Si la resoluciÃ³n Monte Carlo no permite ese umbral, el resultado es INCONCLUSIVE. No se rebajan criterios para aprobar.

BY se publica como correcciÃ³n FDR de la familia y como snapshot acumulativo del registro. BH estÃ¡ disponible para familias con dependencia positiva justificable. El snapshot no convierte retrospectivamente rechazos en promociones; la decisiÃ³n secuencial usa el presupuesto fijo. No se calcula DSR/PBO sin un panel apropiado.

TRAIN y VALIDATION son compartimentos distintos. VALIDATION exige el identificador de un resultado TRAIN PROMISING, mismo contrato matemÃ¡tico/costos/criterios/parÃ¡metros y fechas posteriores. El registro impide reutilizar sus fechas como TRAIN para el mismo activo, incluso cambiando el hash. FINAL_HOLDOUT se rechaza: no se abre desde estos mÃ³dulos.

## Datos y calendario

No hay calendario oficial implÃ­cito. El JSON puede definir timezone, weekly (dÃ­a 0=lunes, hora inicial/final), holidays y overrides. Los cierres se excluyen de los huecos; las ventanas nocturnas cruzan al dÃ­a siguiente. Sin calendario hay advertencia de huecos no clasificados, no una conversiÃ³n inventada.

Metadatos no disponibles (CFD/futuro, tick value, rollover, bid/ask, volumen real, comisiones) se muestran como desconocidos. OHLCV M1 no acredita order flow: una hipÃ³tesis que lo requiere es incompatible. Saltos extremos/volatilidad/precios congelados requieren revisiÃ³n y no se declaran automÃ¡ticamente errores o noticias falsas. Los ejemplos no constituyen calendarios oficiales.

Los originales nunca se rellenan, deduplican ni sobrescriben por el auditor. Para proteger memoria, los detalles mostrados tienen un tope documentado, pero los conteos abarcan todo el dataset suministrado.

## Comandos Windows

Desde D:\tradingBot, demo aislada, destino nuevo:

```powershell
.\.venv\Scripts\python.exe demo_data_statistical.py --output audit/demo-data-statistical-nueva
```

AuditorÃ­a local de un archivo que contenga exclusivamente TRAIN:

```powershell
.\.venv\Scripts\python.exe science_cli.py audit --workspace audit/mi-auditoria --dataset RUTA_TRAIN.csv --audit-config CONFIG_AUDITORIA.json
.\.venv\Scripts\python.exe science_cli.py study --workspace audit/mi-estudio --dataset RUTA_TRAIN.csv --contract HIPOTESIS.json --audit-config CONFIG_AUDITORIA.json
.\.venv\Scripts\python.exe science_cli.py status --workspace audit/mi-estudio
.\.venv\Scripts\python.exe science_cli.py resume --workspace audit/mi-estudio --experiment ID
```

El contrato completo queda archivado en cada resultado. TambiÃ©n puede construirse en Python con `statistical_validator.default_contract(formula, frame, hypothesis, cfg)` antes de llamar `science_service.run`. No se completan fuentes acadÃ©micas ni se inventan metadatos del instrumento.

Para campaÃ±as nuevas del CLI existente, aÃ±adir `--scientific-contract --statistical-config statistical_config.example.json` a create. Los otros argumentos de fuente, presupuesto y transporte siguen siendo los existentes. Activar estos filtros no autoriza llamadas reales. En Streamlit, usar Data Auditor / Statistical Validator o la opciÃ³n de prevalidaciÃ³n al crear una campaÃ±a cientÃ­fica.

Los resultados locales se guardan en scientific_artifacts junto al SQLite del workspace. Incluyen todos los eventos en JSON, informe Markdown, contrato, decisiones, rÃ©gimen, costos y el identificador de auditorÃ­a. No se publican estos artefactos privados en Git.

## VerificaciÃ³n

Verificado antes de la suite final: 21 pruebas nuevas aprobadas (69.88 s); la suite final contiene 22 pruebas nuevas y pasÃ³ Ã­ntegramente salvo la omisiÃ³n PDF preexistente. La suite final tambiÃ©n incluye la comprobaciÃ³n de los estados Streamlit despuÃ©s del recorrido completo y la regresiÃ³n de duplicados antes de generar propuestas.

Demo final `audit/data-statistical-demo-final`: job 313c513bd1d3, una llamada SDK simulada, cero reales, 40 backtests, decisiÃ³n estadÃ­stica PROMISING en datos con ventaja artificial introducida; replay exacto y reanudaciÃ³n sin duplicados. Dos auditorÃ­as cacheadas (datos crudos y configuraciÃ³n de costos del estudio). No es evidencia de ventaja en mercado real.

HistÃ³rico `audit/data-statistical-real-prefix-02/SUMMARY.json`: 389,668 barras del TRAIN ya archivado auditadas; 30,000 barras iniciales estudiadas sin ajuste posterior. PASS_WITH_WARNINGS por calendario/procedencia no verificados, 41,955 registros de volumen ausente/invÃ¡lido opcional, 25 retornos extremos a revisar y 390 alertas de volatilidad. El volumen opcional no bloquea esta hipÃ³tesis OHLC; sÃ­ bloquea hipÃ³tesis que lo requieren.

Resultado real: REJECTED. Horizonte de una barra, 9,864 eventos long / 9,580 short, 28 sesiones. Expectativa neta âˆ’19.7374 / âˆ’19.6728 USD por contrato-evento. IC de la media neta ajustado: [âˆ’21.7862, âˆ’18.2973] / [âˆ’22.1618, âˆ’16.6697]. P de superioridad al benchmark 0.328 / 0.365; BY q 0.5475 para ambas. Costos de estrÃ©s: âˆ’39.7374 / âˆ’39.6728 USD. Son eventos, no PF ni PnL de cartera. Escenario de costos fijo de 20 USD roundtrip, no estimaciÃ³n certificada de broker. El SHA del archivo fuente permaneciÃ³ intacto; no se leyÃ³ el holdout ni se consultÃ³ Gemini.

Comandos realmente ejecutados:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_data_statistical.py --basetemp RUTA_TEMPORAL_NUEVA
.\.venv\Scripts\python.exe demo_data_statistical.py --output audit/data-statistical-demo-final
.\.venv\Scripts\python.exe audit/run_data_statistical_real.py
.\.venv\Scripts\python.exe -m pytest -q -ra --basetemp RUTA_TEMPORAL_NUEVA
```

Los comandos pytest se ejecutaron con TEMP/TMP dentro de carpetas nuevas audit/. Suite completa final: **304 passed, 1 skipped, 0 failed**, 1313.34 s (21:53), 26,619 avisos. Log: audit/science-full.txt. La omisiÃ³n es reportlab.pdfgen no instalado localmente; CI instala reportlab. La evidencia Windows/Linux del SHA publicado se adjunta al PR. Las pruebas iniciales detectaron y corrigieron orden de serializaciÃ³n al reanudar; una expectativa de BY en una prueba nueva se corrigiÃ³ a la fÃ³rmula analÃ­tica, sin modificar el algoritmo para producir aprobaciones.

## LÃ­mites cientÃ­ficos

PROMISING solo permite continuar investigando: no es rentabilidad ni evidencia independiente. Se mantiene la resoluciÃ³n M1/OHLC y sus limitaciones de liquidez, fills y rollover. El bootstrap supone suficiente historia y dependencia de alcance acotado; regÃ­menes y tamaÃ±o efectivo son diagnÃ³sticos, no garantÃ­as.

Los calendarios y metadatos del broker deben proceder de una fuente verificable/configuraciÃ³n explÃ­cita. Ninguna prueba sintÃ©tica confirma las condiciones de ejecuciÃ³n de NQ real. El ledger se comparte por dataset dentro de la base de trabajo; workspaces independientes no forman automÃ¡ticamente un registro mundial coordinado.

La evaluaciÃ³n final del holdout permanece intencionadamente inaccesible desde el descubridor. La prueba real de Gemini no forma parte de esta suite: todos los transportes de prueba estÃ¡n simulados.

## Referencias de mÃ©todo

La correcciÃ³n BY y su factor armÃ³nico se contrastaron con la [documentaciÃ³n oficial de R p.adjust](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/p.adjust.html) y la [implementaciÃ³n pÃºblica de statsmodels](https://www.statsmodels.org/stable/_modules/statsmodels/stats/multitest.html). No se aÃ±adiÃ³ ninguna dependencia. El ajuste no corrige p-values invÃ¡lidos: la validez del bootstrap mantiene sus supuestos y limitaciones explÃ­citos.

## Estado y lÃ­mites de entrega

La implementaciÃ³n y el recorrido sintÃ©tico con SDK simulado, backtester real, persistencia, replay y Streamlit estÃ¡n verificados. La prueba NQ es una evaluaciÃ³n bajo costos declarados y procedencia incompleta; no certifica que sea futuro CME en vez de CFD, volumen institucional, rollover correcto o fills reales. No existe una candidata real prometedora en esta prueba.

No se realizÃ³ una llamada real a Gemini: las instrucciones vigentes prohÃ­ben consumir cuota en las pruebas y no se habilitÃ³ el smoke pendiente. No se instalÃ³ ningÃºn proveedor ni dependencia nueva. La publicaciÃ³n mantiene el PR en borrador sobre V5 sin fusionar dependencias.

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

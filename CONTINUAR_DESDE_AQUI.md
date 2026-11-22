# Entrega Data Auditor / Statistical Validator — 2026-11-22

Rama codex/data-auditor-statistical-validator. Codigo final 2051450.
PR #12 draft sobre PR #11: https://github.com/tonti1/Quantum-War-Room/pull/12
No fusionar; no Gemini real.

- Suite final: 306 passed, 1 skipped, 0 failed, 1390.09 s.
  audit/science-v2-full.txt. Omision local reportlab; instalado en CI.
- Demo final audit/data-statistical-demo-v2: job e28daa29128e, 40 backtests,
  replay exacto, recuperacion sin duplicados, SDK simulado 1, real 0, holdout cerrado.
- Auditoria cache v2; costos obligatorios y columnas reales de volumen comprobadas.
- Historico ya estudiado: audit/data-statistical-real-prefix-02/SUMMARY.json,
  REJECTED. No repetir ni cambiar parametros por ese resultado.
- CI final y SHA: audit/data-statistical-ci.json y cuerpo del PR.
- Reporte completo: REPORT_DATA_STATISTICAL.md. Demos/SQLite/datos quedan ignorados.
- Borrados locales de instaladores son ajenos y no se incluyeron.

Limites externos: calendario/procedencia del contrato y costos reales del broker
no certificados; Gemini real no ejecutado. No hay evidencia de rentabilidad.
No reiniciar la implementacion ni duplicar pruebas ya verificadas sin cambios nuevos.

---
Historial anterior (ACTIVA/PENDIENTE superados por el cierre anterior):

# Cierre pendiente de verificacion final — 2026-11-21

Rama codex/data-auditor-statistical-validator. PR #12 draft sobre PR #11; no fusionar.
Ultimo commit LOCAL 2051450 (todavia no subido): volumen requerido debe existir
y costos del contrato deben ser explicitos. Cache Data Auditor version 2.
24 tests focalizados passed en 71.47 s: audit/science-v2-targeted.txt.

- Suite completa sobre 2051450 ACTIVA: audit/science-v2-full.txt, sesion 53596.
- Demo sobre mismo codigo ACTIVA: audit/data-statistical-demo-v2.txt, sesion 79566.
- NO editar Python durante ejecucion; hashes de replay incluyen codigo raiz.
- Anterior suite: 304 passed / 1 skipped; regresiones posteriores se verifican
  en la suite final. Reportlab ausente localmente, instalado en CI.
- Anterior demo: 40 backtests, replay exacto, sin API real ni holdout.
- Historico ya estudiado y REJECTED en audit/data-statistical-real-prefix-02;
  no repetir busquedas. El cambio final solo endurece contratos/metadatos.

Proximo: leer logs finales, corregir solo fallos reales, actualizar REPORT_DATA_STATISTICAL.md
y esta continuidad con evidencia; commit docs; push; verificar CI SHA nuevo usando
python audit/check_data_statistical_ci.py y --finalize cuando ambos jobs pasen.
PR https://github.com/tonti1/Quantum-War-Room/pull/12.
No publicar audit/, scientific_artifacts, datos, SQLite ni borrados locales ajenos.

---
Historial anterior (estados superados):

# Data Auditor + Statistical Validator — 2026-11-21

Rama codex/data-auditor-statistical-validator, basada en PR #11 sin fusionar.
Implementación actual en data_auditor.py, statistical_validator.py, science_service.py,
science_page.py, science_cli.py y conexiones existentes. No reiniciar ni duplicar.

- 21 pruebas nuevas aprobadas antes de la última ampliación de tests.
- Demo final audit/data-statistical-demo-final: 40 backtests, SDK simulado 1, API real 0,
  replay exacto y reanudación sin duplicados. PROMISING sintético, no rentabilidad.
- Histórico: audit/data-statistical-real-prefix-02; 389668 barras auditadas, 30000
  barras TRAIN estudiadas, REJECTED, archivo original intacto y holdout sin leer.
- Suite completa final: 304 passed, 1 skipped, 0 failed; 1313.34 s.
  Log audit/science-full.txt. Omisión preexistente reportlab; CI lo instala.
- Código guardado en 123f4d2. No quedan fallos locales conocidos.
- Publicación: PR draft sobre rama V5 / PR #11, sin merge. URL y evidencia de CI
  exacta en audit/data-statistical-pr.json y audit/data-statistical-ci.json, y cuerpo del PR.
- Documentación: REPORT_DATA_STATISTICAL.md. No publicar audit/ ni scientific_artifacts.
- Los borrados de instaladores son ajenos: NO incluirlos. Sin autorización de merge
  ni Gemini real. Mantener el smoke anterior en cola sin ejecutarlo.

---
# V5 — entrega verificada localmente, 2026-11-18

Rama codex/v5-scientific-contract. Código 19dd886; no reiniciar ni duplicar.
Suite final: 282 passed, 1 skipped, 0 failed, 1607.94 s. Log audit/v5-verified-full.txt.
Omisión local: reportlab.pdfgen ausente; CI instala reportlab.
Demo audit/v5-verified-paper-demo: 36 backtests, una respuesta simulada, replay
exacto, holdout cerrado. PF 0.381 / 0.169, rechazada; no candidata rentable.
Preservación: 368 hashes sin cambios, audit/v5-release-preservation.json.

Smoke nuevo CAM-bb02903dab73, audit/smoke-v5-01: EN_COLA, cero solicitudes,
maximo un envío, sin reintentos. Ledger anterior copiado mediante lectura inmutable;
originales intactos. NO iniciar API real sin autorización nueva. Comando preparado:
.\.venv\Scripts\python.exe research_cli.py start --workspace audit/smoke-v5-01 --campaign CAM-bb02903dab73 --allow-real-api

Publicación: PR draft apilado sobre PR #10, sin fusionar. URL/CI del SHA exacto
quedarán en audit/v5-published-pr.json y audit/v5-ci.json y en el cuerpo del PR.
No incluir audit/, datos/PDF/SQLite ni borrados locales ajenos de instaladores.

Pendientes científicos: validación real autorizada de Gemini, investigación NQ
con evidencia independiente, revisión semántica de interpretaciones académicas,
operadores adicionales solo auditados, tres candidatas independientes antes de
cartera. Ninguna demo acredita rentabilidad ni fidelidad microestructural de OHLC.
Ver REPORT_V5.md, INTERPRETACION_V5.md y ARQUITECTURA_INVESTIGADOR.md.

---
Historial de trabajo (los estados ACTIVA/PENDIENTE siguientes están superados):

# V5 — cierre en ejecución, 2026-11-17

Continuar hasta terminar; NO reiniciar implementación. Rama codex/v5-scientific-contract.
Último código: 19dd886. Commits nuevos: 0c255fc (evidencia/rúbrica/demo), c7f2c75
(búsqueda y revisión de modelo integradas), ed7a167 y 19dd886 (integridad).

Estado real:
- 45 pruebas focalizadas aprobadas (389.27s), audit/v5-final-targeted.txt.
- BOM/plan anterior: 2 passed; caché/archivo: 4 passed; plan corrupto: 4 passed.
- Suite completa ACTIVA sobre 19dd886: audit/v5-verified-full.txt, sesión 21579.
  NO editar ningún Python mientras se ejecuta. Solo leer el resultado.
- audit/v5-release-full.txt y audit/v5-release-final-full.txt fueron INTERRUMPIDAS
  para corregir integridad; no declararlas aprobadas.
- Demo final: audit/v5-verified-paper-demo, job 271f697dbf00, 36 backtests,
  Gemini simulado una llamada, replay exacto, holdout cerrado. PF 0.381/0.169,
  rechazada. Fuente real, pasaje seleccionado; no réplica ni lectura completa.
- Originales: 368 hashes intactos en audit/v5-preservation-current.json.
- PR #10 sigue draft, sin fusionar, mergeable, CI Windows/Linux verde.
- El índice de código se revisó: sin datos/credenciales. Borrados de instaladores
  son ajenos: conservarlos fuera del commit. audit/, PDF, SQLite y datos no publicar.

Próximos pasos concretos:
1. Leer audit/v5-verified-full.txt. Corregir solo fallos reales y repetir si hace falta.
2. Con suite verde, ejecutar python audit/prepare_v5_smoke.py: crea SOLO una campaña
   EN_COLA nueva, hereda ledger anterior desde backup readonly, no llama Gemini.
   Nunca ejecutar start real sin autorización nueva. Límites locales previos 1 RPM,
   3 RPD, máximo un envío, sin reintentos; no se reconsultó cuota del proveedor.
3. Completar REPORT_V5.md y esta continuidad con resultados exactos y campaña nueva.
4. Revisar/stage SOLO AGENTS.md y los cuatro documentos V5; commit de documentación.
5. Actualizar audit/v5-pr.md y título en audit/publish_v5.py (aún dice fase 1).
   Push rama, crear PR draft sobre codex/gemini-503-recovery (PR #10), sin merge.
6. Verificar CI SHA exacto con audit/check_v5_ci.py; corregir fallos si aparecen.

CLI: --scientific-contract, --research-plan research_plan_v5.example.json,
--candidate-source-id permite revisión citada de texto archivado. academic_searches
son consultas congeladas; metadata sola = SOURCE_UNAVAILABLE. Interpretación Gemini
NO verificada semánticamente; no puntuar información ausente ni certificar réplica.
Nuevas campañas CLI V5 prerregistran scientific_paper_period_guard; período publicado
solapado/desconocido bloquea evidencia forward favorable, sin feedback a TRAIN.

La revisión automática bloqueó un commit por cuota en la sesión anterior; ahora
se guardó correctamente. La cancelación de pytest por PID fue rechazada y se resolvió
verificando comando/carpeta/creación con handle antes de detener solo nuestro proceso.
No hay autorización para Gemini real, trading, modificar main ni fusionar PR.

---
# V5 — estado 2026-11-16

Continuar hasta terminar la misión, sin reiniciar ni duplicar trabajo.
Rama codex/v5-scientific-contract; commits bedcc69 (Fase 3) y a0991dc (política Fase 4).
Fase 2: 251 passed, 1 skipped, 0 failed, audit/v5-generic-full.txt.
Fase 3: 258 passed, 1 skipped, 0 failed, 1517.47s, audit/v5-phase3-full.txt.
Demo CAM-635ed1e36afa: A/B/C simulados, pausa tras 1, reanudación a 3,
replay exacto y holdout null. Fuente C sintética, no lectura de paper real.

Fase 4 en desarrollo: research_policy.py y conexión discovery_v4/research_cli.
Asignación inmutable por dataset, claims transaccionales/idempotentes, prioridad
prerregistrada y presupuesto 60/25/15 configurable. Pruebas en ejecución:
audit/v5-policy-focused.txt. NO modificar Python mientras se ejecutan.
Pendiente: cerrar pruebas Fase 4, suite completa, commit; después rúbrica/evidencia
académica de Fase 5, integración final, demo con paper real, PR borrador y CI.
No hay autorización nueva para Gemini real. No anunciar V5 completa.

---
# V5 — continuar Fase 2 (2026-11-11)

El usuario volvió a pedir continuar HASTA TERMINAR V5, no detenerse al cerrar Fase 1.
Rama codex/v5-scientific-contract; commits cba1c32 (contrato), a16b237 (aislamiento
pytest), a3bf708 (IDs dinámicos y ejecutor compartido). Ningún PR fusionado.

Fase 1 COMPLETA: 247 passed, 1 skipped, 0 failed, 1310.99s;
audit/v5-final-suite.txt. Demo final CAM-e372e0ce9a38, tres ciclos, replay exacto.
Fase 2: 25 pruebas focalizadas pasaron (185.36s), 9 de contabilidad después (9.02s).
Suite completa Fase 2 corriendo: audit/v5-generic-full.txt, basetemp audit/v5-generic-full.
NO editar Python mientras corre. Leer resultado antes de iniciar Fase 3.

Próximos pasos: cerrar Fase 2, implementar registro auditado y entropía causal
(Fase 3), ROBUST_EDGE_FIRST/cola (4), evidencia académica/SSRN/rúbrica (5),
integración y pruebas finales. Usar operadores actuales, sin eval/exec ni nuevas
infraestructuras. Mantener todos los gates y no usar OOS en generación.
REPORT_V5.md refleja límites actuales. No anunciar V5 completa.
La fase 11 real requiere autorización nueva y no debe ejecutarse durante desarrollo.
Preservar los borrados ajenos de instaladores; no incluir audit/, históricos ni SQLite.

---
## Registro de fases anteriores

# V5 — Fase 1 en verificación (2026-11-11)

Rama codex/v5-scientific-contract, commit cba1c32, base PR #10 sin fusionar.
Contrato científico separado del ejecutor, activable con --scientific-contract.
26 pruebas focalizadas pasaron. Suite inicial interrumpida para proteger la colección pytest contra dotenv.
Regresión de aislamiento en subproceso: 1 passed. Suite final: audit/v5-final-suite.txt.
Demo inicial aprobada; demo final: audit/v5-final-demo.txt. No editar Python hasta terminar ambas.
No repetir ni sobrescribir esas carpetas. Próximo paso: leer resultados, corregir
fallos reales si existen, y solo después avanzar al motor de IDs dinámicos.
REPORT_V5.md enumera capacidades implementadas y pendientes. V5 no está terminada.
No ejecutar Gemini real ni reenviar campañas previas; holdout cerrado.

---
## Continuidad anterior

# Corrección Gemini + DSL / HTTP — cierre 2026-11-11

Rama codex/gemini-503-recovery; código guardado en 93110ab. Base PR #9 sin fusionar.
La campaña real CAM-4c9b9fee1eaa YA consumió la autorización previa: un envío,
un ciclo, cero backtests, rechazo Unauthorized operator or fields. No reenviar.
Su respuesta original no se conservó; inspección de SQLite en modo ro.
El rechazo corresponde a una condición conjunta del DSL; no inventar el AST perdido.

Ahora: contrato generado desde OPS/WINDOWS, ejemplos A/B/C, errores con ruta,
operador y hash, checkpoint de rechazo trazable. 429 con ClientError realista,
503 explícito reintentable acotado; RuntimeError genérico nunca autoriza resend.
Mantener todos los límites científicos y el holdout sellado.

Pruebas finales focalizadas: 38 passed en 227.44s, audit/dsl-final-focused.txt.
Demo: audit/dsl-gemini-demo; CAM-d53b167ad9b4, A/B/C simulados, pausa/reanudación,
replay exacto y holdout null; ninguna llamada real en esta corrección.
Suite completa: 235 passed, 1 skipped, 0 failed, 1334.95s; audit/dsl-full-suite.txt.
Conservación final: 368 originales y 14 archivos del smoke anterior intactos.
Nueva campaña preparada SIN API: CAM-4ffdb1a113a9, audit/smoke-dsl-02, EN_COLA,
cero solicitudes/ciclos, un envío máximo sin reintentos; falta autorización nueva.
Informe: GEMINI_DSL_429.md. Publicar el borrador y verificar CI del SHA enviado; nunca fusionar.
No incluir borrados ajenos, tradingBot.rar, audit/, datos ni SQLite.

La siguiente campaña real ya está preparada con --single-request.
No existe autorización para ejecutarla. Comando exacto en GEMINI_DSL_429.md.
La autorización anterior ya fue consumida por el usuario.

---
## Registro anterior (supersedido por el estado de arriba)

# Estado de entrega — autonomía cuantitativa, 2026-11-10

Rama codex/auditoria-fills-nq, apilada sobre PR #8. No se fusionó ningún PR.
Commits verificables: bae5785 (contabilidad), 4c64e32 (integración y despacho DSL),
974e065 (presupuesto de resolución Monte Carlo).
Validación final: 220 passed, 1 skipped, 1256.61 s; audit/autonomy-release-tests.txt.
Omitida: reportlab.pdfgen ausente. Focalizadas del último ajuste: 18 passed.
Conservación final: audit/autonomy-release-preservation.json, 368 originales intactos.
PR en borrador y CI del SHA publicado: audit/autonomy-published-pr.json y audit/autonomy-ci.json.
No confundir el código histórico 4c64e32 con la revisión de entrega.
NO incluir los borrados locales de instaladores/INSTRUCCIONES_SENCILLAS.md ni tradingBot.rar.

Resultados verificados de 4c64e32:
- Suite: 219 passed, 1 skipped, 1276.97 s; audit/autonomy-full-final.txt.
- Focalizadas finales: 13 passed; audit/autonomy-dispatch-tests.txt.
- Demo sintético: audit/autonomia-sintetica-final; CAM-371b2b966dc6,
  A/B/C simulados, pausa ciclo 1, reanudación hasta 3, replay exacto, holdout null.
- NQ: audit/autonomia-nq-final; CAM-d22126ea8dd2, 15 turnos, 10 hipótesis
  A/B diferentes, 5 SOURCE_UNAVAILABLE para C, 20 backtests económicos.
  Todas rechazadas. NO se ejecutó optimización/WFA histórico tras esos rechazos.
- Pausa real CLI tras 11 ciclos/16 manifiestos; reanudación en otro proceso hasta
  15 ciclos/20 manifiestos. Los 16 permanecen idénticos; 20/20 replays exactos.
- audit/autonomia-nq-final/verification.json: 368 originales intactos.
- Primera corrida audit/autonomia-nq-01 INVALIDADA para B: reveló que reversion
  ignoraba el AST. Regresión antes: 1 failed/2 passed; después: 3 familias correctas.
- Cero solicitudes Gemini reales. Ningún dataset, SQLite ni bundle publicado.

Cambio posterior acotado: presupuesto Monte Carlo prerregistrado configurable;
CLI usa máximo 400000 réplicas, con 98400 para 30 hipótesis/2460 comparaciones.
No rebaja alfa/PF/DD ni cambia resultados del prefiltro. Las versiones anteriores
mantienen el cap 20000 salvo configuración explícita. No reescribir contratos viejos.
Replays históricos anteriores requieren el código 4c64e32: conservar esa revisión
para reproducir; el rechazo de versiones diferentes es deliberado.

Guías actuales: REPORT_AUTONOMIA.md e INTERPRETACION_AUTONOMIA.md.
No declarar completa la misión amplia: Gemini real sigue sin probar, C no hace
verificación semántica autónoma de papers, falta auditoría de rollover/calendario,
no hay límite duro de RAM ni equivalencia algebraica completa. No afirmar rentabilidad.
El watcher solo reanuda resultados retryable; desconocidos requieren conciliación.

Comandos de validación (carpetas nuevas para --basetemp):
```powershell
$env:TEMP=(Resolve-Path audit/autonomy-temp).Path
$env:TMP=$env:TEMP
.venv\Scripts\python.exe -m pytest -q --basetemp audit/pytest-nueva-revision
.venv\Scripts\python.exe research_cli.py --help
```
Ver guía para crear una campaña nueva con política fijada antes de probar.
No modificar archivos Python durante tests o experimentos. No iniciar búsqueda
masiva ni real mientras falte autorización y límites gratuitos verificados.

---
## Registro anterior (conservar; sus comandos/revisiones pueden estar superados)
# Continuar — corrección prioritaria de contabilidad NQ (2026-11-04)

Rama: codex/auditoria-fills-nq, basada en PR #8 (sin fusionar).
Alcance limitado por presupuesto: NO se comenzó una búsqueda nueva A/B/C.
Se reprodujo y corrigió el uso del extremo de vela posterior al stop para
brechas intrabar. También riesgo neto de costos, tick configurable y drawdown
adverso. El experimento fija tick 0.25 y pérdida operativa 4%; DD desde pico
puede exceder 4% aunque pérdida inicial permanezca menor: son controles distintos.

Guía ejecutable y límites: AUDITORIA_SIMULADOR_NQ.md.
Nueva corrida privada: audit/nq-m1-corrected-stops. Job efa118c29b9a.
Diez backtests, UNA hipótesis ya existente, rechazada; cero Gemini. Primer
replay idéntico y reanudación conserva los mismos diez IDs. No extrapolar a
rentabilidad ni OOS independiente. Originales en audit/nq-m1-fixed-real intactos.

Focalizadas: 19 passed. Primera suite: 206 passed, 1 skipped, 6 errores de
carpetas temporales ausentes; dos casos repetidos aisladamente pasaron.
La suite repetida usa TEMP/TMP en audit/stop-test-temp y basetemp propio.
Registrar su resultado final y CI del SHA publicado; no confundir CI de PR #8
con esta nueva revisión. No editar Python durante experimentos o pruebas.

Pendiente explícito: auditoría de rolls y sesiones/DST; CLI A/B/C offline con
presupuesto configurable y deduplicación entre ciclos. La CLI actual es fija,
no genera hipótesis nuevas; C requiere fuentes realmente revisadas. No aprobar
estrategias por diferencias de indicadores ni abrir holdout. No retomar V4.4 WIP.

Para continuar el protocolo existente sin Codex:
```powershell
.venv\Scripts\python.exe experiment_nq_m1.py --workspace audit/nq-m1-corrected-stops --resume
```
No cambiar código/datos para reanudar; para una nueva revisión usar carpeta nueva
sin sobrescribir los experimentos previos. Ver guía para el comando inicial.

---
# Continuar — experimento real NQ M1, presupuesto limitado

Rama: codex/experimento-nq-m1. Base PR #7, SHA 2cf276f.
PR #3–#7 verificados sin fusionar y con CI aprobado. No modificar main.
V4.4 quedó conservada en commit local WIP 6177e39 de
codex/v44-investigacion-causal; no está probada ni publicada. No retomarla ahora.

Prioridad del usuario: una demostración real completa, sin nuevas funciones
ni consultas de pago. Se añadió solo experiment_nq_m1.py, dos regresiones y docs.
Una hipótesis matemática existente, parámetros congelados, diez backtests como
máximo, cero Gemini, dos folds walk-forward, costos base/dobles y sensibilidad
solo TRAIN. Filtros no rebajados. Resultado real: OOS_RECHAZADA (etiqueta técnica
Vault; en realidad forward exploratorio dentro del antiguo TRAIN, no OOS nuevo).

Artefactos privados: audit/nq-m1-fixed-real/{REPORT.md,INTERPRETACION.md,
results.json,quality.json,experiment.db,bundles/,all-replays.json} y CSV de
operaciones/diarios. Diez replays aprobados, resultados completos idénticos.
No publicar datos ni métricas privadas. El holdout original sigue sin evaluarse.
El simulador detuvo los escenarios por BRECHA_TOTAL: informar cobertura parcial,
DD de selección 4% distinto de barrera operativa heredada 12%, y diferencia
entre PnL de equidad y PF de operaciones cerradas. No optimizar tras el rechazo.

Pruebas específicas: 2 passed, 4.50 s (audit/nq-fixed-tests-final.txt).
Suite final: 206 passed, 1 skipped (reportlab ausente), 174.86 s.
Log: audit/nq-experiment-suite.txt. Conservación: 368 originales sin cambios;
audit/nq-preservation.json.
CI del SHA final: consultar PR del experimento; no sustituirlo por CI padre.
Enlace PR: audit/nq-published-pr.json una vez creado. Mantener borrador sin merge.

```powershell
cd D:\tradingBot
git status --short --branch
.\.venv\Scripts\python.exe -m pytest -q tests/test_nq_fixed_experiment.py
.\.venv\Scripts\python.exe experiment_nq_m1.py --workspace audit/nq-m1-fixed-real --resume
.\.venv\Scripts\python.exe reproduce.py run audit/nq-m1-fixed-real/replay_bundle/manifest.json
```

Pendientes: procedencia/roll del contrato continuo, calendario de huecos,
costos calibrados, protección y medición intradía más precisa y evidencia
independiente. No se declara rentable ni se autoriza nueva búsqueda.
La próxima decisión debe partir del informe real, no aumentar backtests.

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

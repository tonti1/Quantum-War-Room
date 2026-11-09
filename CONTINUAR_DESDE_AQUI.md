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


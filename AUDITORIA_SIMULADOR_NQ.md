# Auditoría limitada del simulador — 2026-11-04

Prioridad: reparar la medición antes de buscar nuevas estrategias. Base PR #8,
sin fusionar. No se implementó un investigador nuevo ni se llamó Gemini.

## Hallazgos y cambios

- El control intrabar aplicaba el extremo completo de la vela a posiciones
  cuyo stop ya habría cerrado según el propio modelo. Cuatro regresiones
  long/short con/sin gap fallaron antes de la corrección. Ahora el control usa
  el mismo stop-first y apertura adversa que los fills, incluyendo slippage.
  Los gaps NO se recortan artificialmente al límite de la cuenta.
- El sizing ignoraba costos al calcular riesgo de stop. Ahora incluye costos
  y conserva lot_step; el experimento NQ exige contratos enteros.
- tick_size_points permite redondeo adverso de fills y distancias de stop/target
  a ticks completos. La repetición NQ configura 0.25.
- Drawdown ahora incluye excursión adversa stop-aware contra el pico previamente
  observado. Se separan realized_pnl_usd y unrealized_liquidation_pnl_usd.
- El experimento configura pérdida operativa máxima 4% y no abre una posición
  si el riesgo previsto, incluido el comprometido, consume el margen restante
  diario/total. Un gap aún puede cruzar límites; no se oculta la pérdida.
  Pérdida respecto al capital inicial y drawdown desde un pico NO son iguales.

NQ: $20/punto, $5/tick. MNQ: $2/punto, $0.50/tick; ambos tick 0.25.
Fuente: [CME](https://www.cmegroup.com/markets/equities/sp-500-and-nasdaq-100-futures.html).
El experimento ejecutado es NQ, no una simulación MNQ.
Costos legacy: (spread + 2*slippage)*valor_punto + comisión RT, una vez por
operación. Con 0.25/0.25/$5 son $20 NQ; en estrés $40. En synthetic_bid_ask
spread/slippage van en fills y solo la comisión se descuenta explícitamente.

## Ejecución local sin Codex ni API

Desde D:\tradingBot, carpeta nueva para cada revisión de código:

```powershell
.venv\Scripts\python.exe experiment_nq_m1.py --source data/NQ_1min_continuous.csv --workspace audit/nq-local-01
.venv\Scripts\python.exe experiment_nq_m1.py --workspace audit/nq-local-01 --resume
```

Presupuesto fijo: UNA hipótesis, DIEZ backtests, dos umbrales de sensibilidad
TRAIN, dos folds cronológicos, costos base/dobles. No selecciona parámetros
con forward. Reanudación exacta por checkpoints/manifiestos y registro en Vault
AISLADO del workspace. Reanudar no repite experimentos. No cambiar código,
datos o configuración durante una ejecución. La versión se verifica al reanudar.

Esta CLI ejecuta un protocolo fijo; NO genera nuevas hipótesis A/B/C ni representa
autonomía de descubrimiento completa. No crear carpetas para repetir la misma
hipótesis buscando aprobación. La memoria entre carpetas no está deduplicada.
El laboratorio C requiere evidencia académica revisada; no se inventaron fuentes.

## Evidencia privada y límites

Originales PR #8 intactos en audit/nq-m1-fixed-real. No reinterpretar sus cifras
como equivalentes a la corrección. Nueva repetición: audit/nq-m1-corrected-stops,
REPORT.md, results.json, quality.json, experiment.db, CSV y replay_bundle.
La hipótesis sigue rechazada; ninguna candidata aprobada.
No atribuir la diferencia exclusivamente al stop: también cambian sizing,
redondeo, medición de DD y límite operativo prerregistrado para la repetición.

Solo precios del TRAIN original; timestamps globales para delimitar sesiones.
Holdout final sin evaluar. Forward interno exploratorio, no OOS independiente.
No hay certificación financiera: OHLC no revela secuencia de ticks, liquidez,
colas, fills parciales o gaps exactos; los costos son supuestos. El contrato
continuo y sus empalmes siguen sin verificación independiente. La agrupación
de sesiones y calendario (incluyendo transiciones DST) requiere auditoría
adicional antes de afirmar exactitud de sesiones CME. No se alteró el corte
histórico existente ni se certificaron reglas vigentes de ninguna firma.

Próximo incremento: resolver esas limitaciones y conectar generadores existentes
con una CLI de presupuesto A/B/C y deduplicación entre ciclos. No ampliar búsquedas
ni declarar rentabilidad antes de ello. Resultados exactos de tests en continuidad.

# Experimento único NQ M1 — presupuesto limitado

Esta rama parte del PR #7 verificado. No incorpora la exploración V4.4, que se
conserva localmente en codex/v44-investigacion-causal, commit WIP 6177e39 sin
verificar ni publicar. Ningún PR se fusiona.

## Protocolo fijado

Una hipótesis de laboratorio A, ejecutable con el DSL existente: dependencia
serial local de retornos de un minuto, escalada por volatilidad causal.
Fórmula: corr(r_t, lag(r,1),41) * r_t / std(r,20), con r_t=Close_t/Close_(t-1)-1.
Umbral fijo ±0.30, entrada en siguiente apertura, máximo ocho barras, SL 1.7 ATR,
TP 2.5 ATR. No se seleccionan parámetros ni se consulta Gemini.

Se auditan todos los timestamps, pero precios únicamente del antiguo TRAIN
(60% del 80% de sesiones iniciales). Se reserva adicionalmente el 20% de ese
prefijo. Sobre el resto se usa chronological_folds existente: TRAIN inicial de
80 sesiones, dos tests consecutivos de 60 sesiones, embargo de una sesión.
La segunda ventana de TRAIN se expande; los parámetros siguen congelados.
Forward exploratorio dentro del antiguo TRAIN, con exposición previa desconocida:
no se presenta como OOS independiente ni se abre el holdout final original.

Diez backtests máximos: TRAIN/test x dos folds x costos base/dobles, más dos
sensibilidades en el primer TRAIN (umbrales .24 y .36). Las sensibilidades no
sustituyen la estrategia fija. El contrato científico existente conserva un
presupuesto de multiplicidad conservador superior a los diez ensayos efectivos.
PF mínimo 1.20, DD máximo de selección 4%, PnL neto positivo, mínimo 30 trades,
bootstrap y razones de rechazo. El simulador mantiene su barrera operativa Flex
heredada del 12%: si termina anticipadamente se informa cobertura incompleta.

Supuestos de ejecución, sin calibración con broker: NQ $20/punto, contratos
enteros, máximo uno, riesgo objetivo $125; cuenta $100000. Spread 0.25 puntos,
slippage 0.25 por lado y comisión $5 RT: costo explícito $20 por contrato cerrado
base y $40 en estrés. Sin bid/ask histórico ni redondeo explícito a tick; no es
reproducción de fills reales ni certificación de FundingPips.

## Artefactos privados y reproducción

La ejecución real está en audit/nq-m1-fixed-real/. No publicar esa carpeta.
REPORT.md muestra resultados; INTERPRETACION.md aclara cobertura, pérdidas
flotantes al detenerse y sensibilidad. results.json contiene configuración,
fórmula, ventanas, incertidumbre y veredictos. CSV separados de trades y daily
por fold/costo. experiment.db conserva los diez manifiestos y Strategy Vault;
bundles/ conserva los diez bundles offline, all-replays.json sus verificaciones.

```powershell
cd D:\tradingBot
.\.venv\Scripts\python.exe -m pytest -q tests/test_nq_fixed_experiment.py
# Recuperar el mismo experimento; no crear otro para buscar mejores resultados:
.\.venv\Scripts\python.exe experiment_nq_m1.py --workspace audit/nq-m1-fixed-real --resume
```

Para reproducir un bundle sin volver a investigar:
```powershell
.\.venv\Scripts\python.exe reproduce.py run audit/nq-m1-fixed-real/replay_bundle/manifest.json
```

Ejecutar desde la misma versión del código/dependencias: cualquier diferencia
impide reanudar. El ejecutor verifica el hash del prefijo y el protocolo, usa
checkpoints del backtester y no repite backtests confirmados. Se detectó una
diferencia NaN/null entre resultados nuevos y cacheados; el ejecutor normaliza
ambos usando clean existente antes de registrar evidencia inmutable.

## Pruebas y límites

Fixtures sintéticas; sin API. Se verifica que precios inválidos en forward/holdout
originales no se parsean, y que una interrupción en el tercer backtest conserva
los dos resultados confirmados, reanuda, guarda Vault y reproduce offline sin
duplicar experimentos. Suite y CI finales: CONTINUAR_DESDE_AQUI.md y PR.

Resultado real: hipótesis rechazada. Las métricas y datos derivados se mantienen
locales. No se ajusta después de conocer forward. Faltan validación del proveedor
continuo/rolls, clasificación de huecos frente al calendario, calibración de
costos y evidencia independiente. El truncamiento por riesgo impide interpretar
los folds como ventanas completamente recorridas. No sumar TRAIN solapados.
No investigar otra hipótesis sin un nuevo protocolo y presupuesto explícitos.

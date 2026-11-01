# Quantum War Room V3.2 — Investigación multirrégimen, riesgo y memoria

## Qué implementa

### 1. Más hipótesis auditables
- **Tendencia:** cruce EMA, momentum intradiario, `ema_pullback`, `volatility_expansion`.
- **Reversión:** RSI, Z-score, `bollinger`, `session_mean` (media intrasesión causal **no VWAP**, pues no usa volumen).
- **Rupturas / académica:** ORB, retest ORB, canal móvil, momentum de cierre y `volatility_breakout` (compresión previa y ruptura).
- Son **13 lógicas preprogramadas**. Gemini selecciona y describe su hipótesis; nunca genera Python ejecutable sin auditoría. Los textos académicos se tratan como fuentes no confiables; las adaptaciones **no reproducen** automáticamente un paper.

### 2. Prefiltro TRAIN multirrégimen
- Selecciona 4 ventanas cronológicas disjuntas, espaciadas por calendario de sesiones **antes de observar los beneficios**. Por defecto 18 sesiones cada una, si hay al menos 72 sesiones de entrenamiento.
- Etiqueta las ventanas retrospectivamente con información de TRAIN: alcista, bajista, lateral o de alta volatilidad. **No garantiza que aparezcan los cuatro tipos**; ninguna se elige por sus resultados.
- Cada estrategia se evalúa aisladamente, primero con costos asumidos y luego con costos dobles. Se agregan beneficios y pérdidas brutos para calcular el PF conjunto de esas ventanas; no se promedian ratios.
- Requiere por defecto PF base y estrés ≥1.20, PnL positivo, operaciones suficientes, al menos 2 ventanas positivas, DD dentro de límite y cero brechas.
- Si no hay al menos 72 sesiones TRAIN, continúa con el prefiltro reciente de compatibilidad de V3.1 y lo señala como limitado.
- Las ventanas **reinician el capital**; no son el drawdown de una cuenta continua ni sustituyen walk-forward y holdout.

### 3. Optimizador de riesgo en Python
- En el prefiltro prueba el riesgo original y, cuando la variante está cerca de ser viable o incumple límites, compara 40% y 65% del riesgo por operación.
- Selecciona usando PnL bajo costos dobles / drawdown, rentabilidad neta y consistencia entre ventanas.
- Guarda `risk_multiplier` por familia **dentro de su especificación**, antes de versionarla en Strategy Vault. Los backtests posteriores usan el multiplicador seleccionado.
- Se conserva siempre el límite de riesgo conjunto de la cuenta. Este optimizador no ajusta las reglas después de mirar el holdout; sus resultados deben superar walk-forward aparte.

### 4. Strategy Vault y memoria
- Guarda hipótesis, mecanismo, falsación, regímenes, resultados por ventana, tamaños de riesgo probados y clasificación del rechazo (`MUESTRA_INSUFICIENTE`, `VENTAJA_NO_DEMOSTRADA_TRAIN`, `RIESGO_NO_ADMISIBLE`, etc.).
- Gemini recibe resúmenes compactos de fallos de la misión, misiones anteriores y hipótesis de Strategy Vault **sólo de TRAIN**. No lee el holdout/OOS para crear o ajustar hipótesis.
- Una memoria de experimentos no reentrena Gemini: sólo brinda contexto en nuevos prompts.
- Los informes Obsidian incorporan tablas de ventanas y riesgo y conservan las bitácoras reales y cronología UTC.

## Límites aún importantes

- **No** hay descubrimiento irrestricto de estrategias, búsqueda autónoma de miles de papers ni implementación arbitraria de sus metodologías.
- Los precios se modelan con velas OHLC, con reglas de ejecución simplificadas. Faltan ejecución real con ticks Bid/Ask, costos exactos del CFD y modelado completo de FundingPips Zero y retiros.
- La clasificación de régimen es *descriptiva retrospectiva*, no un predictor de régimen negociable en directo.
- El cálculo de PF combinado entre ventanas reseteadas no constituye track record de una cartera real. Las conclusiones definitivas requieren walk-forward independiente y prueba final reservada, idealmente contra datos del broker y distintos periodos.
- Backtests son cálculos sobre datos históricos, no garantías de retorno. **No hay estrategias certificadas ni trading real.**

## Pruebas locales

- 76 pruebas de pytest aprobadas (incluye 9 nuevas V3.2).
- Misión de integración con 814,993 velas M1, remuestreadas a M5, **Gemini simulado**: completada en ~11 segundos en este entorno; 4 ventanas, 3 registros de Vault, holdout sellado, reporte generado. No predice tiempos en Windows ni valida rentabilidad.

# V4.1 — primer incremento científico verificable

Base: PR #4 (`1cebaff`), dependiente de PR #3. Ambos revisados al iniciar:
borradores sin fusionar, CI Windows/Linux aprobado. Rama nueva:
`codex/v41-investigador-cuantitativo`. No duplicar el supervisor, archivo ni Vault.

## Implementado

AST extendido con logaritmo, raíz, diferencia, retorno, covarianza y correlación
rolling. Conserva tipos, ventanas positivas, límites de nodos/profundidad, dominio
numérico y ejecución al siguiente open. El investigador V4.1 usa un prompt
econométrico independiente del prompt legacy de indicadores. Los nombres de las
tres familias existentes son adaptadores de ejecución; `mathematical_family`
describe libremente el mecanismo científico, no una lista de indicadores.

Cada propuesta exige hipótesis falsable, justificación, supuestos, causas de
fracaso, datos, frecuencia, origen y fuentes. Se normaliza y asigna SHA-256.
Un contrato persistente se guarda antes de TRAIN con fórmula, hash de datos,
semilla y criterios fijados por Python. Reescribirlo con otra hipótesis provoca
un error de integridad. El contrato viaja en los manifiestos offline y se vincula
con experimentos/resultados por identificador. Se guardan tiempos reales de
inicio/finalización de hipótesis; los backtests conservan sus registros de tiempo,
versiones, ventanas, costos y resultados en la infraestructura existente.

Solo se aceptan hipótesis originales del agente (`original_agent`, fuentes vacías).
Las propuestas que afirman derivarse de papers se rechazan en este incremento:
todavía no existe ingestión/revisión verificable del texto completo. No se atribuyen
resultados NQ a bibliografía ni se convierten referencias del modelo en hechos.

Python evalúa las seis variantes numéricas existentes sin Gemini adicional.
Además del mejor resultado, registra sensibilidad: número de variantes admisibles
y sus scores. V4.1 rechaza islas donde menos de tres de seis variantes pasan TRAIN.
La memoria previa y el ciclo de rechazo/reanudación permanecen exclusivamente TRAIN.

## Protocolo de incertidumbre

La partición V4 conserva TRAIN, dos ventanas forward congeladas y holdout final.
Cada ventana y escenario de costos mantiene PF mínimo `max(1.20, configurado)`,
PnL neto positivo, muestra de operaciones, drawdown y restricciones de riesgo.
La nueva UI y demo inicializan drawdown V4.1 en 4%, sin alterar campañas previas.

Se agregan PnL netos por sesión, incluyendo sesiones sin operaciones. Se requieren
al menos 40 sesiones por ventana. Un bootstrap circular de bloques de cinco
sesiones estima intervalo percentil de 95% y un p aproximado bajo media nula
centrada, con corrección finita `(1+excedencias)/(B+1)`.
Se usa Bonferroni sobre `hipótesis máximas × 6 variantes × 4 escenarios forward`.
El número de réplicas queda fijado antes de probar: 2.000..20.000, según presupuesto.
Si la resolución Monte Carlo no alcanza alpha/numero_de_pruebas, se rechaza la
evidencia por resolución insuficiente. Intervalo positivo, PnL positivo y p
corregido deben coincidir; PF alto por sí solo no aprueba.

Esto es un diagnóstico exploratorio, NO una garantía formal de error familiar
bajo dependencia arbitraria, cambio de régimen o selección humana adaptativa.
Bloque fijo y estacionariedad local son supuestos; falta sensibilidad al tamaño
de bloque y confirmación externa independiente. Protocolos muy grandes pueden
necesitar más resolución que el máximo implementado y no producir aprobaciones.
No se optimizan los controles después de ver OOS.

## Uso

En Streamlit: activar V4, luego **V4.1: contrato científico e incertidumbre** al
crear una campaña NUEVA. Elegir número máximo de hipótesis y drawdown antes de
iniciar. El supervisor se pausa al agotar ese presupuesto, aunque resten ciclos.
CPU cooperativa por invocación: `scientific_cpu_seconds` (120 por defecto, máximo
3600), comprobada entre evaluaciones; no equivale a aislamiento duro y se reinicia
al reanudar el proceso. Tiempo, hipótesis, API y experimentos conservan los límites
y checkpoints anteriores. Las variantes son seis por hipótesis, no ilimitadas.

```powershell
.\.venv\Scripts\python.exe discovery_v4.py --demo audit/demo-v41-nueva --scientific
.\.venv\Scripts\python.exe -m pytest -q tests/test_scientific_research.py
.\.venv\Scripts\python.exe -m pytest -q -ra
```

La carpeta debe ser nueva. Demo: dependencia serial de retornos escalada por
dispersión causal, OHLC sintético, cero Gemini real y ningún EMA/RSI como fórmula.
No se fuerza evidencia favorable. Bases/reportes/bundles bajo audit/, fuera de Git.

## Pendiente explícito

- Lectura completa, verificación y auditoría de fuentes académicas; crítica del
  modelo con fuentes revisadas y adquisición de hipótesis desde papers.
- Selección y prueba de independencia/diversidad de tres estrategias; estudio de
  cartera y FundingPips. No se activan automáticamente con tres PF favorables.
- Presupuesto CPU acumulativo entre procesos e imposición dura CPU/memoria.
- Controles de búsqueda múltiple más adecuados para investigación adaptativa,
  sensibilidad de bootstrap y tamaños de bloque, cambios de régimen y potencia.
- Búsqueda simbólica numérica más amplia: actualmente Gemini compone AST libre
  dentro del vocabulario autorizado y Python explora umbral/riesgo. No aprende
  operadores nuevos ni prueba todos los modelos econométricos posibles.
- El holdout final no se abre. No se afirma que exista una estrategia rentable.

## Evidencia de entrega

PR #5 borrador, basado en #4: https://github.com/tonti1/Quantum-War-Room/pull/5
Commit funcional df0cd47. Suite final local: 181 passed, 1 skipped (reportlab),
208.38 s; audit/v41-release.txt. Focalizadas: 27 aprobadas.
Demo nueva: dos hipótesis originales rechazadas TRAIN, cero API real. Replay
idéntico en cinco comprobaciones, incluyendo resultado completo.
SHA-256 de 368 archivos originales intactos. Índice de 123 archivos sin incidencias.
CI Windows/Linux se verifica sobre el SHA del PR #5; consultar sus checks,
no deducir su resultado a partir de los PR padre.

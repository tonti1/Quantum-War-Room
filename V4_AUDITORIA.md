# V4 — Reparación académica y descubrimiento acotado

2026-11-02. Rama: `feat/descubrimiento-matematico-v4`. Markdown para Obsidian.
Solo investigación; sin trading ni MT5.

## Causa y reparación

El motor admitía `breakout.mode=formula`, incluida la inyección simbólica local,
pero el informe académico usaba una lista independiente de cinco modos. Una
fórmula válida completaba sus backtests y fallaba al preparar el reporte.
Se reprodujo el ValueError con el módulo original del commit `498e272` y una
propuesta sintética. `academic_protocol` ahora usa `engine.validate_specs` para
todas las familias y guarda la fórmula normalizada. Conserva las restricciones
de citas y la etiqueta de adaptación, nunca réplica certificada. No se autoriza
una fórmula solamente por añadir su nombre a una lista.
Se conserva la corrección local del import `get_job` en `campaign_page.py`.

## Recuperación

- Respuesta recibida que no cumple esquema: checkpoint `rejected`, motivo en
  eventos, siguiente intento dentro del presupuesto. Reiniciar no la reenvía.
- Espera local de cuota cancelada ANTES del envío: `retryable`, sin incrementar
  solicitudes. Resultado externo desconocido: intervención, nunca reenvío ciego.
- Se conserva un reintento de 429 RPM con espera, presupuesto local y limitador
  global persistente. La espera de cuota es interrumpible.
- Bloqueos SQLite identificados: máximo dos reintentos por misión, persistidos.
  Otros errores técnicos o de integridad pausan conservando la misión activa.
- Tres candidatas TRAIN no autorizan cartera ni holdout: queda validación
  pendiente. Se retiró su apertura automática desde el ciclo de descubrimiento.
  No se borraron los métodos de validación final ni evidencias anteriores.

## Integración matemática

`math_dsl.py`: AST V4 tipado, vectorizado, campos OHLC, constantes, álgebra,
comparaciones, booleanos, lag positivo, media, desviación, EMA, extremos y zscore.
Lista cerrada; máximo 64 nodos, profundidad 10, ventanas 1..256. Datos ordenados
y finitos; divisiones dinámicas inválidas/warmup no generan señal. No ejecuta
código generado. Engine ejecuta al open siguiente. `symbolic_formulas.py`
mantiene fórmulas antiguas.

El worker solicita AST con `mathematical_discovery_v4=true` en configuración de
una misión/campaña nueva, usando transporte y cuotas existentes. No se cambia
la configuración de campañas reales. El optimizador legacy conserva sus variantes.
El runner especializado `discovery_v4.run(job_id)` aún no está seleccionado por UI:
ensaya seis variantes de umbral/riesgo, tres segmentos TRAIN, costos normales y
dobles: 36 backtests por hipótesis. Memoria persistente y fallos alimentan la
siguiente propuesta. PF neto mínimo 1.20, muestra, PnL y drawdown son filtros
TRAIN, no garantía. Vault conserva candidatas independientes sin aprobación OOS.
Deduplicación canónica/conmutativa, no equivalencia algebraica general.
Presupuesto de 1..20 hipótesis y tiempo limitado.

## Evidencia

```powershell
.\.venv\Scripts\python.exe -m pytest -q -ra
.\.venv\Scripts\python.exe -m pytest -q tests/test_academic_recovery_v4.py tests/test_math_v4.py tests/test_campaign_checkpoints.py
.\.venv\Scripts\python.exe discovery_v4.py --demo audit/demo-nueva
```

La carpeta demo debe ser nueva: semilla 42, datos sintéticos, SQLite separado,
cero solicitudes Gemini y sin cargar `.env`. Tests aislados de bases y credenciales.
**154 passed, 1 skipped, 77.43 s**. Omitido render PDF por `reportlab.pdfgen`
ausente. Avisos de deprecación NumPy/Pandas. Log: `audit/v4-repair-release-final.txt`.
Tres ciclos con worker real y SDK simulado: propuesta inválida, 429, reintento,
backtests y reinicio sin nuevas llamadas; nueve envíos simulados. Otras pruebas
inyectan bloqueo SQLite, integridad, resultado desconocido, corte de proceso y rollback.
Demo: dos hipótesis, COMPLETADO, cero solicitudes. Bundle nuevo reproducido offline:
operaciones, PnL, drawdown, PF y resultado completo idénticos.
Logs, bundles y bases de prueba quedan en audit/, fuera de Git.
Conservación: SHA-256 de 368 archivos originales (base real, data/ y reports/)
sin diferencias. Publicación: PR #3 en borrador, sin fusionar.

## Límites y próximos pasos

- No se reanudó ni migró la campaña real. Desplegar y reanudar conserva sus intentos
  previos y permite regenerar el reporte con el auditor corregido.
- Sin Gemini real ni cuota consumida. No hay temporizador Windows para despertar
  campañas pausadas: reanudación explícita. Resultados de red inciertos requieren
  conciliación. Recuperación técnica automática limitada a bloqueo SQLite.
- Falta integrar runner especializado con Streamlit/supervisor y definir promoción
  OOS independiente/prerregistrada con control de búsqueda múltiple. Ninguna
  candidata se declara rentable. Holdout final no utilizado para desarrollar.
- AST acotado no es aislamiento de CPU/memoria del sistema operativo. Pendiente
  proceso aislado, auditoría de unidades/rangos y búsqueda paramétrica más amplia.
- Probar interrupción dentro de la optimización V4 dedicada y equivalencia entre
  misiones; las pruebas actuales de interrupción cubren infraestructura compartida.
- Verificar CI del nuevo PR: el éxito Windows/Linux de PR #2 no lo sustituye.

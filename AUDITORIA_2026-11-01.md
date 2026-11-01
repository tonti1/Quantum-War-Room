# Quantum War Room: auditoría y correcciones verificadas

Fecha: 1 de noviembre de 2026 (America/Cancun).

Publicación en GitHub: [VALIDACION_GITHUB.md](VALIDACION_GITHUB.md) contiene la
verificación renovada y el alcance de la rama. Los registros brutos, respaldos y
scripts locales citados a continuación se conservan en la máquina y se excluyen
del árbol publicado; no son requisitos para ejecutar la suite.

## Alcance y resultado

Revisión de arquitectura, supervisor, trabajador, SQLite, Gemini, contadores, carga de datos, validación temporal, Strategy Vault y reportes. Se corrigieron fallos reproducibles y se añadieron pruebas. Esto mejora la fiabilidad del laboratorio; **no demuestra ventaja estadística ni certifica ninguna estrategia**.

No se implementó trading real, no se cambiaron credenciales y no se llamó a Gemini real. No se reanudó ninguna campaña del usuario. Los procesos que ya estaban abiertos deben reiniciarse para cargar el código nuevo; sus estados históricos no se reescribieron.

## Respaldo y conservación

- Respaldo: `backups/audit_20261101T171539Z/`, 404 archivos con SHA256 en `manifest.json`. Incluye fuentes originales, pruebas, datos, reportes y logs. Credenciales excluidas deliberadamente.
- SQLite respaldado mediante la API online `Connection.backup`, con `integrity_check=ok`; no mediante copia insegura de un archivo WAL activo.
- `audit/preservation.json` verifica 285 archivos de datos/reportes/preferencias y todos los registros originales de 17 tablas: sin pérdidas ni alteraciones. Incluye memorias, Strategy Vault, eventos y contadores históricos.
- No se modificaron reportes históricos de Obsidian.
- Incidente de aislamiento documentado: la configuración duplicada `tests/pytest.ini` impedía cargar el `conftest.py` raíz al ejecutar pruebas individuales. Algunas reproducciones añadieron nueve misiones sintéticas, tres campañas y dos reservas sintéticas. Se identificaron por ID y contra el respaldo, se exportaron a `audit/quarantined_test_artifacts/database_rows.json` y se retiraron exclusivamente esos registros y sus archivos locales. El contador añadido por la prueba se descontó exactamente. La comprobación posterior acredita la conservación de todas las filas originales. El script de limpieza es de una sola ejecución; no forma parte del arranque.

## Hallazgos y correcciones

| Prioridad | Causa comprobada | Corrección / evidencia |
|---|---|---|
| Alta | El supervisor declaraba exclusividad en un comentario, sin adquirirla. Dos procesos podían lanzar la misma investigación. | Bloqueo del sistema operativo por campaña y misión, liberado también al morir el proceso. Prueba con un segundo proceso real; el segundo no entra y sí puede entrar después de liberar el primero. El proceso propietario escribe su PID. |
| Alta | Una misión completada pendiente de inspección se sustituía por otra al reanudar. Los ciclos y solicitudes se contabilizaban antes de persistir la evaluación. | Se conserva `current_job_id` hasta terminar evaluaciones; commit único de ciclos, solicitudes y liberación del checkpoint. Se reproduce una excepción durante inspección y se comprueba reanudación sin repetir la misión ni contar dos veces. |
| Alta | Errores de `worker.run` invocado desde el supervisor no pasaban por el manejador CLI, dejando `EJECUTANDO`. | Envoltorio común con transición a ERROR/CANCELADO y restauración del contexto. Las misiones completadas no se ejecutan otra vez. |
| Alta | La UI de misiones escribía EN_COLA después de iniciar el hijo, pudiendo pisar EJECUTANDO o COMPLETADO. | La preparación ocurre antes del lanzamiento; después solo se actualiza PID. El supervisor conserva propiedad de su PID. |
| Alta | `with sqlite3.connect(...)` confirma/revierte, pero no cierra la conexión. | `ClosingConnection` cierra siempre al salir del contexto, también en errores. Se prueba que la conexión deja de aceptar SQL. Las migraciones anteriores y sus pruebas concurrentes siguen pasando. |
| Alta | Pruebas podían escribir reportes, memorias y SQLite reales, y el motor desactivaba su auditoría bajo pytest. | Fixture autouse aísla DB, datos, reportes, preferencias y Obsidian; clave vacía. Se archiva la configuración pytest duplicada. Se elimina el bypass `PYTEST_CURRENT_TEST` del motor y se comprueban contador y registro real de ejecución. |
| Alta | Gemini contabilizaba solicitudes antes de esperar cuota; una cancelación podía contarse como envío. Reintentos ocultos del SDK podían eludir la reserva. | Contabilización inmediatamente antes del despacho, después de reservar. SDK con un intento y timeout de 60 s; cada reintento explícito vuelve a reservar. Cliente cerrado por contexto. Transporte simulado verifica cierre, contador y cancelación sin consumo. |
| Alta | Esperar cuota podía superar el presupuesto temporal de la campaña. | Deadline heredado por misión, comprobado durante espera de cuota y pausas entre propuestas. Una reserva cancelada por deadline no genera solicitud y deja PAUSADO. No se interrumpen violentamente cálculos numéricos en curso. |
| Alta | La campaña llamaba WFA/OOS a ventanas contenidas en el conjunto completo usado para seleccionar parámetros. | Resultado nuevo `REPLAY_TRAIN_FAVORABLE`, `independent_oos=False`; UI y nuevos reportes explican su alcance TRAIN. Las etiquetas históricas se conservan, pero se interpretan como desarrollo. `walkforward.evaluate_walk_forward` sigue siendo el procedimiento separado que selecciona dentro de cada fold. |
| Alta | El sello final era por campaña, permitiendo reutilizar el periodo en otra campaña o misión. | Ledger persistente compartido de periodos finales; reserva transaccional antes de evaluar y conservada ante fallos. Rechaza periodos solapados aunque cambie el nombre/hash del CSV; consulta evidencia legacy disponible. Prueba entre campañas y misión, con admisión de un periodo futuro separado. |
| Media | Worker convertía `hold_minutes` a barras, pero supervisor/Vault podían usar otra duración. | Normalización en la entrada común del motor; todos los consumidores usan la temporalidad efectiva del frame. Prueba de 20 minutos con barras de cinco minutos. |
| Media | Normalización OHLC admitía infinitos, capaces de contaminar cálculos. | Rechazo explícito de infinitos; prueba de regresión. |
| Media | El heartbeat solo avanzaba entre ciclos y la recuperación dependía del estado/PID. | Heartbeat periódico durante trabajo; recuperación desde UI basada en exclusividad del proceso. |
| Media | La prueba del limitador exigía una espera adicional incompatible con el límite adicional de siete solicitudes/30 s. | Se comprueban las ventanas móviles de 30 y 60 s directamente, conservando ambos límites. Se elimina la espera real de 31 segundos de otra prueba usando reloj simulado. |

## Arquitectura revisada

- `app.py`, `campaign_page.py`, `settings_page.py`, `vault_page.py`: Streamlit y lanzamiento de procesos. Separación de vistas presente, pero sigue habiendo acoplamiento a SQLite y funciones de investigación.
- `worker.py`: generación, optimización, compuertas TRAIN, validación y exportación en un módulo grande. `autonomous_campaign.py`: ciclo, evidencia y evaluación final. `lab_runtime.py` concentra exclusividad y contexto de ejecución.
- `core.py`, `research_registry.py`, `research_memory.py`: persistencia, linaje y memorias. Se mantienen tablas anteriores; el ledger de holdout es aditivo. No se migran resultados históricos a etiquetas de rentabilidad.
- `engine.py`, `synthetic_execution.py`, `strategy_screen.py`, `train_risk_recovery.py`, `optimizer.py`, `symbolic_formulas.py`: simulador OHLC, costos sintéticos y selección. Se conserva el rechazo de ejecución arbitraria de propuestas.
- `temporal_split.py`, `walkforward.py`, `validation_plan.py`: cortes por sesión y validación cronológica. La evaluación independiente de familias y el replay de campañas tienen alcances distintos.
- `research_reports.py`, `research_sources.py`, `academic_protocol.py`, `academic_charts.py`: fuentes, exportación y trazabilidad. La disponibilidad de fuentes remotas no se verificó mediante descargas.

## Verificación reproducible

Usar el Python del entorno existente:

```powershell
cd D:\tradingBot
.\.venv\Scripts\python.exe -m pytest -q -ra
.\.venv\Scripts\python.exe -m pytest -q tests\test_audit_regressions.py
.\.venv\Scripts\python.exe audit\verify_preservation.py
.\.venv\Scripts\python.exe audit\smoke_processes.py
```

- Baseline aislado, antes de cambios funcionales: **94 passed, 1 failed, 1 skipped**. El fallo era la aserción temporal del limitador. `audit/baseline-isolated.txt`.
- Cinco reproducciones nuevas fallaban antes de corregir: `audit/reproductions.txt`. La primera ejecución de la suite con el fixture introdujo colisiones de nombres de directorios temporales; se corrigieron en el aislamiento, no en el producto, antes del baseline definitivo.
- Resultado final: **108 passed, 1 skipped**; motivos y avisos en `audit/final-tests.txt`. Pruebas añadidas: `tests/test_audit_regressions.py`.
- Streamlit: `AppTest` ejecuta las cinco páginas sin excepciones. La prueba de servidor real verifica `/_stcore/health=ok`.
- Supervisor: ciclo con datos sintéticos, backtester real y generador Gemini simulado; 1 ciclo, 8 backtests, 0 solicitudes API y pausa por presupuesto. También ejecutado en un subproceso real dentro de `audit/smoke_lab`, sin credenciales. `audit/process-smoke.json`.
- Entorno instalado: `audit/environment-lock.txt` (`pip freeze`). Sirve como registro del entorno comprobado, no como certificación de portabilidad a otro sistema.

## Limitaciones pendientes y criterios científicos

1. **No se probó Gemini real**: disponibilidad de modelos configurados, permisos, respuesta del proveedor y cuotas reales permanecen sin verificar. El limitador protege exclusivamente llamadas que usan esta SQLite; no otros equipos/clientes. Un corte entre incrementar el contador y enviar puede dejar una solicitud contada sin despacho: contabilización conservadora, no facturación certificada.
2. **No hay certificación estadística**: PF, PnL, filtros, estrés y Monte Carlo no controlan por sí solos selección múltiple, dependencia, sobreajuste ni significancia. Faltan protocolo prerregistrado, intervalos de incertidumbre adecuados, control de múltiples hipótesis y validación verdaderamente futura. Las semillas permiten reproducir simulaciones locales; no garantizan reproducir respuestas de Gemini.
3. **Holdout legacy**: el ledger puede reconocer aperturas antiguas que tengan trazas/snapshots disponibles. No puede reconstruir consultas históricas realizadas fuera del programa ni evidencias borradas. Por prudencia bloquea periodos solapados globalmente para este laboratorio NQ; una extensión multiinstrumento requiere identidad de mercado explícita. Una reserva interrumpida se considera consumida y no debe borrarse para intentar otra vez.
4. **Simulador OHLC**: sigue siendo un proxy. La comprobación intrabar conservadora puede señalar brechas usando extremos posteriores a un stop supuesto; no conocemos la secuencia real sin ticks. No se implementan todas las reglas de fondeo, noticias, payouts ni ejecución real. No se cambió esa hipótesis de modelado sin datos que permitan validarla.
5. **Parada cooperativa**: las esperas de cuota son interrumpibles y la llamada SDK tiene timeout, pero un backtest o exportación en curso puede terminar antes de observar la pausa. El checkpoint no convierte todos los archivos y SQLite en una única transacción; un fallo durante exportación puede requerir regenerar un reporte.
6. **Modelo de concurrencia**: cada supervisor/worker es un proceso. El contexto aún utiliza variables de entorno del proceso; no debe reutilizarse para ejecutar dos workers en hilos del mismo intérprete. Los bloqueos nuevos no protegen procesos antiguos que continúen ejecutando código previo a la actualización.
7. **Deuda de arquitectura**: módulos grandes, esquema sin versionado central y copias obsoletas de módulos bajo `tests/` y `tests/tests/`. La colección evita las pruebas duplicadas; las copias se conservaron como archivos históricos. Conviene convertir el proyecto en paquete y separar servicios/persistencia/UI en una iteración posterior con migraciones explícitas.
8. **Entorno**: persisten avisos de deprecación Pandas/NumPy del entorno instalado; no se ocultaron. La prueba de procedencia PDF se omitió porque falta `reportlab`, usado para construir su fixture. No se instalaron/actualizaron dependencias ni se utilizaron credenciales para completar la auditoría. Git no estaba disponible en PATH; trazabilidad mediante respaldo, manifiestos y registros de pruebas.

Restauración: detener procesos antes de restaurar. Recuperar únicamente los archivos de código necesarios desde el respaldo. **No sobrescribir `state.db` ni datos/reportes actuales como parte de una restauración rutinaria de código**: podrían contener trabajo posterior al respaldo. El ledger nuevo no debe eliminarse para volver a consultar holdouts consumidos.

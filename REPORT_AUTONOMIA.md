# Investigador autónomo — integración del 9 de noviembre de 2026

Rama de desarrollo basada en PR #8, sin fusionar ningún PR. La corrección del
simulador se conservó en bae5785; los cambios locales ajenos no se incluyeron.

## Funcionalidad integrada

La primera corrida histórica detectó un defecto adicional: el adaptador reversion
aceptaba formula pero ejecutaba z-score heredado. Una regresión de equivalencia
entre señales del AST y los tres adaptadores falló solo en reversion antes del
arreglo. Se corrigió el despacho; audit/autonomia-nq-01 queda como evidencia
INVALIDADA para el laboratorio B, sin borrar ni reemplazar sus archivos.

- research_cli.py controla el supervisor existente, sin otro servidor: create,
  start, status, pause, resume, cancel, quota y export.
- Workspace aislado, SQLite, Vault, informes, checkpoints y replay existentes.
  Solo se copian precios del TRAIN original mediante experiment_nq_m1.prepare;
  el dataset original se lee sin modificarse. No se abre el holdout final.
- A/B/C se turnan dentro del supervisor. C sin pasajes revisados registra
  SOURCE_UNAVAILABLE y permite continuar a A/B, sin gastar una petición.
- Se rechazan estructuras AST ya examinadas, incluso dentro del mismo laboratorio
  o en una campaña posterior del mismo workspace. Cambiar parámetros no crea un
  mecanismo nuevo. El presupuesto científico por dataset permanece inmutable.
- Prefiltro económico: primeras 15000 barras TRAIN, costos base y dobles. Solo
  permite rechazar; una superviviente pasa al optimizador anidado existente con
  seis variantes y validación posterior congelada. No selecciona fechas por PnL.
- PF mínimo 1.20, DD de referencia 4%, PnL neto positivo, muestra, sensibilidad,
  incertidumbre y multiplicidad conservados. Prefiltros cuentan en el presupuesto.
  Se amplió únicamente el presupuesto computacional Monte Carlo prerregistrado:
  30 hipótesis planifican 2460 comparaciones y 98400 réplicas. El anterior cap
  20000 no permitía resolver alfa=.05 en ese presupuesto. No se redujo alfa ni
  se aumentó el número de hipótesis tras observar resultados.
- Transporte común de worker.py: JSON, DSL seguro, contratos científicos, memoria
  TRAIN compacta y crítica solicitada a Gemini antes de responder. No código libre.
- RPM/RPD conservadores configurables por modelo y reserva TPM por modelo. El
  límite global de solicitudes es conservador entre modelos. Los CLI comparten
  audit/gemini-research-quota.db; clientes externos/otros equipos no se contabilizan.
  Tokens de entrada se acotan por bytes UTF-8 y se reserva además la salida máxima;
  no es medición exacta de tokens facturados. No se gasta API para contarlos.
- Peticiones desconocidas quedan bloqueadas por durable_proposal. Un lote de una
  hipótesis puede reservar tres envíos para rechazos explícitos reintentables.
  --watch-hours permite reanudación acotada solo de estados retryable; no reactiva
  cancelaciones, pausas manuales ni resultados desconocidos.

## Comandos Windows

Ejecutar desde D:\tradingBot con la misma revisión de código durante una campaña.
Las rutas siguientes son ejemplos de un workspace NUEVO; create imprime CAM-…:

```powershell
.venv\Scripts\python.exe research_cli.py create --workspace audit/mi-investigacion --source data/NQ_1min_continuous.csv --cycles 15 --total-hypotheses 30
.venv\Scripts\python.exe research_fixtures.py --output audit/mi-investigacion/fixtures.json
.venv\Scripts\python.exe research_cli.py start --workspace audit/mi-investigacion --campaign CAM-ID
.venv\Scripts\python.exe research_cli.py status --workspace audit/mi-investigacion --campaign CAM-ID
.venv\Scripts\python.exe research_cli.py pause --workspace audit/mi-investigacion --campaign CAM-ID
.venv\Scripts\python.exe research_cli.py resume --workspace audit/mi-investigacion --campaign CAM-ID
.venv\Scripts\python.exe research_cli.py cancel --workspace audit/mi-investigacion --campaign CAM-ID
.venv\Scripts\python.exe research_cli.py export --workspace audit/mi-investigacion --campaign CAM-ID
.venv\Scripts\python.exe research_cli.py quota --workspace audit/mi-investigacion
```

Los informes están en WORKSPACE/reports/CAM-ID/. results.json conserva fórmulas,
contratos, métricas y manifiestos. La cuota mostrada es del ledger real separado;
fixtures usan fixture-quota.db y no descuentan cuota real.

Segundo lote en el MISMO workspace, sin resetear presupuesto:

```powershell
.venv\Scripts\python.exe research_cli.py create --workspace audit/mi-investigacion --cycles 15 --total-hypotheses 30
```

Las mismas fixtures serán rechazadas como duplicadas, no producirán hipótesis
nuevas por sí solas. Para investigación nueva se necesita el transporte Gemini
autorizado o propuestas nuevas y explícitas; no un generador aleatorio disfrazado.

## Gemini real: desactivado por defecto

No se ejecutó ninguna llamada real durante desarrollo. No se leen archivos .env.
La clave debe existir ya en el entorno del proceso cuando el usuario lo autorice.
No pegarla en informes, configuración ni comandos guardados.

No se puede recomendar 14 RPM/450 RPD como cuota garantizada de Flash Lite.
Consultar el modelo exacto y sus límites gratuitos en
[AI Studio](https://aistudio.google.com/) y la
[documentación oficial](https://ai.google.dev/gemini-api/docs/rate-limits).
La cuenta del usuario no fue inspeccionada. Crear un JSON local de límites con
verified_free_tier=true SOLO después de verificarlo. Ejemplo de límites locales,
no afirmación sobre disponibilidad del proveedor:

```json
{"verified_free_tier":true,"rpm":1,"rpd":3,"tpm":64000,
 "max_input_bytes":48000,"max_output_tokens":1600}
```

Si la cuota real es inferior, reducirlos; si TPM no permite el contexto, el envío
se debe detener, no asumir facturación gratuita. Modelo configurable sin código:

```powershell
.venv\Scripts\python.exe research_cli.py create --workspace audit/mi-investigacion --cycles 1 --total-hypotheses 30 --model MODELO_VERIFICADO --limits audit/limites-verificados.json
.venv\Scripts\python.exe research_cli.py start --workspace audit/mi-investigacion --campaign CAM-NUEVA --allow-real-api
```

Este smoke permite hasta tres envíos incluyendo 429; no se ha ejecutado. Para una
campaña autorizada más larga, --watch-hours 12 mantiene el proceso disponible para
cuota reintentable. El equipo debe estar encendido. Tras reinicio usar resume con
el mismo workspace/CAM; no se instaló una tarea programada ni un servicio.

## Verificación y límites

La revisión 4c64e32 obtuvo 219 passed/1 skipped. Demo sintético A/B/C con pausa,
reanudación y replay exacto. Lote NQ CAM-d22126ea8dd2: diez hipótesis A/B,
cinco turnos C sin fuentes, veinte backtests, todas rechazadas por el prefiltro.
Reanudación 11→15 ciclos conservando 16 manifiestos previos y veinte replays
exactos; 368 originales comprobados sin cambios. No se ejecutó WFA histórico
posterior porque ninguna superó el filtro económico. Resultados privados:
audit/autonomia-nq-final/reports/CAM-d22126ea8dd2/.
La revisión posterior cambia solo el presupuesto de simulaciones estadístico;
no se reutiliza la validación histórica para escoger variantes. Los bundles
anteriores se reproducen con su código exacto 4c64e32, no con otra versión.

Resultados exactos de la revisión final en CONTINUAR_DESDE_AQUI.md y los logs
locales audit/autonomy-*. Las pruebas no sustituyen una validación de fills reales.
Ver INTERPRETACION_AUTONOMIA.md para capacidades no completadas. No declarar
terminada la misión completa ni rentabilidad a partir de esta integración.

## Cierre local verificado

Revisión funcional 974e065: 220 passed, 1 skipped (reportlab.pdfgen ausente),
1256.61 s. Log audit/autonomy-release-tests.txt. Últimas focalizadas: 18 passed.
Persisten advertencias de deprecación de NumPy/pandas; no se ocultaron ni se
alteraron asserts. Conservación final: 368 archivos originales sin cambios.
El CI remoto del SHA publicado se registra en el PR, no se presupone aprobado.

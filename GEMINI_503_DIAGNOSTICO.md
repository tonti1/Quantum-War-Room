> Registro histórico de la reparación 503. El smoke CAM-4c9b9fee1eaa ya fue
> ejecutado por el usuario: una respuesta real, rechazada por el DSL, cero backtests.
> La autorización de un envío está consumida. No ejecutar los comandos históricos
> de este documento. Estado actual y nueva prueba: GEMINI_DSL_429.md.

# Recuperación Gemini 503

## Diagnóstico comprobado

El investigador fuerza SDK attempts=1 para que cada envío reserve cuota. Antes,
durable_proposal solo clasificaba 429 como reintentable. Una respuesta HTTP 503
dejaba started: al reanudar se trataba como resultado desconocido y se impedía
reenviar. Además, el runner solo tenía una oportunidad de recuperación.

Eso explica las campañas pausadas; NO demuestra la causa del 503 en Google.
La respuesta OK de una petición breve prueba conectividad/modelo, no que la
misma infraestructura pueda atender el contexto científico en ese momento.
No se examinó el script privado de la llamada mínima ni se ejecutaron peticiones
reales para comparar: tamaño/configuración exactos de esa llamada no confirmados.

| Propiedad | Investigador |
|---|---|
| Prompt | Esquema de ejecución, DSL, contrato, rol y memoria TRAIN compacta; mayor que una petición OK |
| Salida | application/json; sin response_schema del SDK; validación posterior por Python |
| Temperatura | 0.4 |
| Límite salida | 1600 por defecto, configurable por modelo (1..8192) |
| Timeout | 60000 ms por defecto, configurable (1000..120000) |
| SDK | google-genai 1.75.0 inspeccionado localmente |
| Reintentos SDK | attempts=1 explícito; sin capa oculta adicional |

El SDK instalado contiene una política de cinco intentos cuando se habilitan
HttpRetryOptions sin número explícito; retry_args(None) usa un solo intento.
No se presupone que el script mínimo utilice reintentos. Se conserva attempts=1
y se gestiona la recuperación una sola vez en los checkpoints del investigador.

## Cambios

- HTTP 503/429 explícitos: retryable con código, número de envíos y not_before.
  Backoff exponencial 2, 4 segundos más jitter [0,1], persistente e interrumpible.
  El cooldown global 429 y el RPD siguen aplicándose además de este backoff.
- Máximo tres envíos por propuesta y presupuesto del trabajo; al agotarse, failed.
  Se registran cuotas por envío. No hay reintentos adicionales del SDK.
- Timeout/desconexión/excepción sin respuesta: resultado desconocido, nunca se
  deduce que un 503 escrito en un mensaje sea una respuesta HTTP comprobada.
- Reanudación de éxito usa la propuesta archivada. Pausa durante backoff no envía.
- Diagnósticos nuevos en eventos Gemini transport: modelo, versión SDK, bytes/hash
  del prompt, modo JSON, límite de salida, timeout, duración, código y resultado.
  No se registran claves, prompts completos, cuerpo de error del proveedor ni
  históricos. Se retiró del transporte el volcado completo de prompt/respuesta.
- No se migran automáticamente antiguos started a retryable: esa información no
  basta para demostrar que Google rechazó el envío. No modificar ni borrar esos
  checkpoints. Nuevas pruebas siempre en workspace aislado.

## Smoke real: preparado, NO ejecutado

Usar límites gratuitos realmente verificados y la clave ya disponible en el
entorno del proceso. No poner claves en el archivo de límites ni leer .env.
El siguiente create no llama Gemini. Elegir una carpeta nueva:

```powershell
cd D:\tradingBot
$cid = .\.venv\Scripts\python.exe research_cli.py create --workspace audit/smoke-503-01 --source data/NQ_1min_continuous.csv --cycles 1 --total-hypotheses 30 --model gemini-3.5-flash-lite --limits audit/503-smoke-limits.json --single-request
```

Solo DESPUÉS de autorizar un envío real:

```powershell
.\.venv\Scripts\python.exe research_cli.py start --workspace audit/smoke-503-01 --campaign $cid --allow-real-api
.\.venv\Scripts\python.exe research_cli.py status --workspace audit/smoke-503-01 --campaign $cid
.\.venv\Scripts\python.exe research_cli.py export --workspace audit/smoke-503-01 --campaign $cid
```

--single-request persiste tanto el presupuesto del lote como el máximo de envíos
del checkpoint en uno: ni 503 ni resume dispararán una segunda solicitud. Si
obtiene una hipótesis válida, el pipeline ejecuta el DSL y la evaluación local.
La aceptación científica no está garantizada; un rechazo es un resultado válido.
Si hay 503, se conserva failed y hace falta nueva autorización para otro envío.

Para campañas nuevas normales no usar --single-request: tienen hasta tres envíos
por hipótesis; recuperan 503 conocidos dentro del mismo runner. Los resultados
desconocidos siguen requiriendo conciliación, no una repetición a ciegas.

## Evidencia

32 pruebas focalizadas aprobadas. Incluyen 503→503→éxito y 429→503→éxito usando
worker, validación DSL y backtest Python reales con SDK simulado; caché al
reanudar, agotamiento de presupuesto, pausa y ausencia de texto privado en logs.
La suite completa y el resultado de publicación se registran en continuidad.
El usuario autorizó un único envío sin reintentos. Sigue pendiente de ejecución:
GEMINI_API_KEY no está disponible en el proceso de Codex. No se leyó .env.
No se declara satisfecho el criterio real con simulaciones.

Campaña ya creada (no volver a crearla): CAM-4c9b9fee1eaa, workspace
audit/smoke-503-01. Desde una terminal donde la variable ya esté disponible:

```powershell
cd D:\tradingBot
.\.venv\Scripts\python.exe research_cli.py start --workspace audit/smoke-503-01 --campaign CAM-4c9b9fee1eaa --allow-real-api
.\.venv\Scripts\python.exe research_cli.py export --workspace audit/smoke-503-01 --campaign CAM-4c9b9fee1eaa
```

No ejecutar una prueba directa adicional: consumiría otra solicitud. Un 503 o un
JSON inválido también consume el único envío autorizado. Los checkpoints antiguos
con resultado desconocido no se modifican ni se reenvían automáticamente.
La recuperación de 503 se integra en el runner V4 usado por research_cli; el
worker anterior conserva su recuperación específica de cuota por minuto.

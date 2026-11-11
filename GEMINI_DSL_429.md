# Corrección Gemini → DSL y recuperación HTTP

## Evidencia de la primera solicitud real

Lectura SQLite en modo ro de audit/smoke-503-01/research.db: campaña
CAM-4c9b9fee1eaa, un ciclo y una solicitud; job c36680d5c6a8 completado
con propuesta rechazada. El checkpoint conserva únicamente state=rejected y
reason=Unauthorized operator or fields. La respuesta original NO se conservó.
El diagnóstico confirma google-genai 1.75.0, una tentativa SDK, 4233 bytes de
prompt, 4604 caracteres de respuesta y 6.375 segundos; no había response_schema.
No es posible recuperar qué operador/campo concreto devolvió Gemini.

Se localizó el rechazo en math_dsl.validate: una condición compartía el mismo
mensaje para operador desconocido y conjunto de campos incorrecto. Ninguna de
esas causas puede afirmarse como contenido de la respuesta perdida. El prompt
anterior describía el DSL manualmente; la corrección elimina esa fuente de
ambigüedad y mejora la trazabilidad, sin aceptar operadores nuevos ni aliases.

## Cambios

- math_dsl.generation_contract se deriva de OPS/WINDOWS y especifica campos,
  aridad, ventanas, hojas y límites. Ejemplos causales de sintaxis A/B/C; no son
  resultados académicos ni afirmaciones de rentabilidad.
- El prompt distingue laboratorio de familia de ejecución y solicita una única
  fórmula/hipótesis en la familia pedida, manteniendo los otros slots requeridos.
- JSON MIME estructurado continúa activo. No se presenta como garantía de schema:
  la validación local estricta del JSON/AST sigue siendo obligatoria.
- DSLValidationError identifica ruta y operador seguro; no guarda AST ni prompt
  completo en el diagnóstico. El rechazo conserva laboratorio, tipo, versión,
  SHA-256 del texto recibido, estado y razón tanto en checkpoint como en resultado.
- Reanudación de una propuesta rechazada conserva sus diagnósticos sin otra llamada.
- Los mocks 429 usan ClientError real del SDK; las expectativas de contabilización
  y reintentos se mantienen. Un RuntimeError que contenga 429/503 NO habilita resend.
- HTTP 503/429 explícitos conservan backoff y presupuesto persistentes. Cada envío
  reserva cuota; SDK attempts=1. Un resultado desconocido sigue bloqueado.

## Validación

Pruebas nuevas: 10 passed (audit/dsl-contract-tests.txt). Incluyen A/B/C reales
hasta backtest con SDK simulado, manifiestos, duplicados, reanudación, JSON inválido,
campos inválidos, operador desconocido y ventana futura. C utiliza exclusivamente
una fuente sintética marcada como tal, en un workspace de prueba.
La primera corrida focalizada encontró una aserción del límite de complejidad en
el texto del prompt; se conservó esa indicación, sin cambiar el test.
Focalizadas finales: 38 passed, 107 warnings, 227.44s; audit/dsl-final-focused.txt.
Demo: audit/dsl-gemini-demo, CAM-d53b167ad9b4; tres ciclos A/B/C, pausa tras uno,
reanudación y replay exacto en operaciones/PnL/DD/PF/resultado completo. Holdout null,
cero llamadas reales. Se guardaron 108 manifiestos de backtest; las tres hipótesis
fueron rechazadas por PF/PnL/estabilidad y, según laboratorio, drawdown o muestra.
Suite completa sobre código 93110ab: **235 passed, 1 skipped, 0 failed**, 1334.95s.
Log: audit/dsl-full-suite.txt. Omitida por reportlab.pdfgen no disponible; persisten
avisos de deprecación NumPy/Pandas. Conservación final: 368 originales y 14 archivos
de la campaña real anterior idénticos (audit/dsl-preservation-final.json).

## Limitaciones

No se ha ejecutado una segunda solicitud real. Esta corrección no demuestra que
Gemini vaya a producir una fórmula admitida en un único intento. Un error JSON,
un rechazo científico o un 503 también consumen el envío autorizado.
No se atribuye el 503 original a tamaño, timeout o JSON sin evidencia del proveedor.
Las campañas antiguas no se reescriben; la respuesta perdida no puede reconstruirse.
Los filtros PF/DD, costos y separación TRAIN/forward/holdout no se modifican.
Ningún resultado de estas pruebas certifica rentabilidad.

## Nueva campaña real preparada — NO ejecutada

Workspace: audit/smoke-dsl-02. Campaña: CAM-4ffdb1a113a9. Estado EN_COLA, cero ciclos y
cero solicitudes. Modelo gemini-3.5-flash-lite, un ciclo, máximo un envío persistente,
SDK sin reintentos. Límites locales gratuitos verificados conservados. Solo TRAIN NQ M1.
El presupuesto científico prerregistrado se mantiene; no se rebajan umbrales.
La autorización anterior se consumió en CAM-4c9b9fee1eaa. Esta campaña requiere
NUEVA autorización antes de ejecutar start. No recrear ni sobrescribir la anterior.

Después de autorizar, desde una terminal con GEMINI_API_KEY ya configurada:

```powershell
cd D:\tradingBot
.\.venv\Scripts\python.exe research_cli.py start --workspace audit/smoke-dsl-02 --campaign CAM-4ffdb1a113a9 --allow-real-api
.\.venv\Scripts\python.exe research_cli.py status --workspace audit/smoke-dsl-02 --campaign CAM-4ffdb1a113a9
.\.venv\Scripts\python.exe research_cli.py export --workspace audit/smoke-dsl-02 --campaign CAM-4ffdb1a113a9
```

Repetir la demostración sin API en una CARPETA_NUEVA:

```powershell
.\.venv\Scripts\python.exe demo_scientific_labs.py --demo audit/demo-dsl-nueva
.\.venv\Scripts\python.exe -m pytest -q tests/test_v4_pipeline.py::test_v4_429_retry_is_bounded_and_counted
```

Suite ejecutada con TEMP/TMP audit/dsl-suite-temp y --basetemp audit/dsl-full-suite.
No reutilizar esos temporales para una nueva ejecución: escoger una carpeta nueva.

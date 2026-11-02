# V4: supervisor, estados y monitor Streamlit

Fecha: 2026-11-02. Rama `codex/integracion-descubridor-v4`.
Base: PR #3, commit `55f1da3`. Verificado antes de trabajar: borrador abierto,
sin conflictos (`mergeable=true`, `clean`), CI Windows y Linux aprobado.
No se fusionó ni modificó main. El PR de esta etapa se apoya en la rama del #3.

## Activación y recorrido

En Investigación autónoma, activar **Descubridor matemático V4 (DSL auditado)**
al crear una campaña. Solo cambia la configuración de la campaña nueva.
El supervisor despacha `discovery_v4.run` cuando `v4_pipeline=true`; conserva
el mismo bloqueo de proceso, presupuesto, asociación de misión y checkpoint de
ciclo. No ejecuta el inspector legacy que reutilizaba TRAIN como validación.
Las familias rotan entre ciclos, incluso si el lote tiene una sola hipótesis.

Gemini produce AST mediante el transporte, cuota global y propuestas persistentes
existentes. Python ejecuta seis variantes fijas (umbral y riesgo) por hipótesis,
36 backtests TRAIN como máximo: seis variantes por tres ventanas por dos costos.
La reserva local se realiza antes de cada envío; 429 permite un reintento acotado
si queda presupuesto. Agotar el presupuesto local tras producir resultados
termina el lote; no deja una campaña bloqueada esperando llamadas imposibles.
Una misión sin presupuesto ni propuesta queda pausada explícitamente.

Los fallos SQLite de bloqueo llegan al supervisor y conservan su recuperación
persistente de dos reintentos. Resultado API desconocido, integridad u otros
fallos no se convierten en rechazos científicos. Pausa/cancelación interrumpen
las siguientes evaluaciones; reanudar utiliza propuestas y backtests confirmados.

## Estados persistentes

`HIPOTESIS → TRAIN → CANDIDATA → WALK_FORWARD → OOS_FAVORABLE_NO_CERTIFICADA /
OOS_RECHAZADA / SIN_MUESTRA → VAULT`.
Alternativas: `HIPOTESIS → RECHAZADA_FORMULA` y `TRAIN → RECHAZADA_TRAIN → VAULT`.
Las transiciones permitidas se validan y registran en checkpoints transaccionales.
VAULT conserva el veredicto; no significa aprobación automática.

El monitor deriva fórmulas únicas, rechazos y variantes completadas de registros
duraderos, sin contadores volátiles. Muestra estados y razones por misión e
hipótesis; la cabecera muestra fase y tiempo transcurrido, incluidas pausas.
Los contadores históricos de backtests siguen en el ledger existente.

## Separación temporal y evidencia

Partición fija por sesiones, determinada antes de generar fórmulas:

- Último 20%: holdout final, nunca evaluado por esta integración.
- Primer 60% del bloque de desarrollo: TRAIN (aproximadamente 48% del total).
- Resto del desarrollo: dos ventanas forward consecutivas, con una sesión de
  embargo al inicio de cada una. Cada ventana requiere al menos 200 barras.

Se congelan fórmula y parámetros antes de evaluar ambas ventanas. Es un
walk-forward de parámetros congelados, sin reoptimización entre ventanas;
no es el walk-forward expansivo legacy. Todas las hipótesis del lote se generan
y optimizan antes de evaluar el bloque forward. La memoria que se envía al modelo
solo contiene TRAIN y rechazos de esquema. Los resultados forward se archivan
separadamente; no entran en ranking, ajuste de riesgo ni generación posterior.

Cada ventana debe superar PF neto `max(1.20, min_profit_factor)`, muestra mínima
configurada, PnL neto positivo, drawdown y ausencia de brecha, con costos normales
y dobles (spread, slippage y comisión). Ningún umbral se relajó para las pruebas.
El informe y Strategy Vault distinguen forward del holdout final; no se escriben
resultados forward en `holdout_json`. No hay selección automática de cartera.

Una exposición TRAIN previa registrada para el mismo hash de archivo que se
solape con forward bloquea la etiqueta OOS y registra `SIN_MUESTRA`. Esto no
demuestra ausencia de exposición externa: archivos reempaquetados, decisiones
humanas y búsqueda repetida pueden invalidar independencia. Por ello la evidencia
es exploratoria, no certificación ni garantía de rentabilidad.

## Reproducir

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_v4_pipeline.py
.\.venv\Scripts\python.exe -m pytest -q -ra
.\.venv\Scripts\python.exe discovery_v4.py --demo audit/demo-integrada-nueva --pipeline
```

La carpeta debe ser nueva. Demo con semilla 42, OHLC sintético y cero Gemini real;
SQLite y reportes separados bajo audit/. No carga `.env`. Los tests usan bases
temporales, SDK simulado y AppTest de Streamlit. Se cubren dos ciclos reales del
supervisor V4 con rechazo y bloqueo SQLite, 429 y reservas, pausa/cancelación,
reinicio del supervisor, terminación abrupta de un proceso Python entre backtests,
preservación de manifiestos/ledger, rechazo de contaminación temporal, estados
favorables y rechazados, monitor Streamlit y exclusión de OOS de la memoria.
Las ramas de evidencia favorable usan métricas simuladas explícitas; la demo
no se presenta como estrategia rentable.

## Límites

- No se ejecutó campaña real, no se consumió Gemini ni se alteraron credenciales.
- Gemini y el AST siguen limitados por el esquema auditado; no hay Python libre.
  Falta aislamiento duro por proceso de CPU/memoria del intérprete.
- No se implementa selección/certificación de cartera ni apertura final automática.
  Requiere protocolo prerregistrado independiente y autorización posterior.
- No hay control formal de comparaciones múltiples ni garantía de independencia
  frente a exposición fuera de los registros locales. Deduplicación limitada a
  identidad canónica, datos, versión del código, semilla y configuración científica.
- La búsqueda de parámetros sigue siendo pequeña y predeterminada; no descubre
  operadores nuevos fuera del DSL. Memoria del modelo: máximo cuatro resúmenes
  TRAIN pertinentes entre los cien registros más recientes.
- Reanudar Windows sigue siendo explícito desde Streamlit; no se instala servicio.
- PDF local requiere reportlab, ausente en este entorno; CI lo instala.

## Resultado final local

168 passed, 1 skipped (reportlab), 96.82 s. Log: audit/v4-integrated-release-verified.txt.
14 pruebas de integración aprobadas. Demo integrada: dos hipótesis, COMPLETADO, cero API.
Replay nuevo archivado en audit/v4-integrated-replay.json.
Operaciones, PnL, drawdown, PF y resultado completo coinciden exactamente.
Las dos hipótesis sintéticas fueron rechazadas en TRAIN; no se forzó promoción.
SHA-256 de 368 archivos originales sin diferencias, incluidos state.db, data/
y reports/. Índice de publicación: 119 archivos, sin incidencias.

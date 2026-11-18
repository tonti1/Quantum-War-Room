# Arquitectura del investigador V5

## Flujo existente integrado

Supervisor → asignación persistente → laboratorio → Gemini simulado/autorizado →
contrato científico → AST auditado → especificación STR → Python TRAIN → filtros →
memoria TRAIN → siguiente hipótesis. Forward se evalúa con candidatas congeladas y
se registra aparte; el holdout final no participa.

ScientificProposal exige version, research_lab, hypothesis, formula y
execution_policy_id. Hypothesis conserva sus campos científicos obligatorios;
Python no completa fórmulas, parámetros o hipótesis ausentes. fixed_atr_v1 define
la política financiera inicial (SL 1.7 ATR, TP 2.5 ATR); los riesgos y criterios
quedan en el protocolo de la campaña. to_execution(slot) es compatibilidad legacy;
to_generic_execution produce IDs STR sin obligar a tres familias financieras.

math_dsl.operator_registry describe exclusivamente operaciones implementadas y
probadas. sign_entropy calcula entropía de signo en ventana pasada/presente;
warmup y dominios inválidos no autorizan entradas. Una operación desconocida se
archiva con UNSUPPORTED_OPERATOR y executable=false, nunca se instala ni ejecuta.

## Política y memoria

research_policy.plan convierte 60/25/15 en cupos enteros mediante restos mayores.
Las preguntas se ordenan por valoraciones documentadas antes de experimentar.
claim fija el plan por dataset TRAIN, usa BEGIN IMMEDIATE y devuelve la misma
asignación para un trabajo/intento repetido. Los planes anteriores se conservan;
no se habilitan consultas nuevas al reanudarlos. No se leen resultados forward
para ordenar preguntas o reasignar presupuesto. No agotar cupos no autoriza
traspasarlos silenciosamente a otra familia.

A/B conservan origen original_agent; C usa paper_extrapolation. IDs diferentes no
certifican mecanismos independientes. Los detectores de estructura equivalente y
los controles de señales/operaciones/PnL alineado se reutilizan.

## Literatura y revisión

Las consultas de academic_searches quedan prerregistradas. Cada ciclo académico
hace una búsqueda acotada; SSRN tiene prioridad. Las consultas exitosas se cachean.
Solo la negativa local a reservar una petición antes de enviarla admite espera
acotada; no hay reintentos de transporte desconocido dentro del ciclo.
El límite local bibliográfico existente es 20 solicitudes/24 horas y separación
mínima de tres segundos. No equivale a garantizar disponibilidad del proveedor.

La descarga automática sigue limitada a PDF arXiv versionado. SSRN/Crossref y
OpenAlex pueden proporcionar solo metadata. Otros PDFs se adjuntan con permiso e
identidad atestados. No se eluden restricciones. OpenAlex se consulta sin claves;
una negativa del proveedor produce indisponibilidad, no alta ni pago automático.

El perfil de revisión de un candidato añade source_review al contrato:
source_id, passage, methodology, limitations, relation y differences. La relación
es adaptation o derived_hypothesis; no se admite declarar réplica. La cita debe
estar en el fragmento visible y en el texto archivado. Se valida toda la ciencia y
el AST antes de guardar la revisión. Python sustituye el ID de fuente por la
versión revisada de forma determinista. El texto generado queda etiquetado como
interpretación no verificada semánticamente y no recibe puntuación automática.

La rúbrica independiente paper_assessment exige citas previamente examinadas para
cada puntuación o hallazgo. Información ausente = desconocida/0. Los pesos son
25 falsabilidad, 25 datos/metodología, 20 estadística, 20 economía y 10 réplica
independiente. Los umbrales de prioridad son 80/65, configurables. Un abstract no
sustenta puntos de metodología/robustez/ejecución. Otra versión del mismo artículo
no cuenta como réplica independiente. replication_intent describe intención, nunca
un resultado de réplica certificado.

Los períodos anotados se comparan con fechas, sin leer precios reservados. Las
nuevas campañas CLI V5 prerregistran scientific_paper_period_guard: un período
solapado o desconocido impide el veredicto favorable de evidencia externa. Los
resultados y diagnósticos forward no alimentan memoria TRAIN.

## CLI académico

Todos estos JSON se guardan en un archivo y se ejecutan con:

```powershell
.\.venv\Scripts\python.exe research_cli.py paper --workspace RUTA_WORKSPACE --paper-request RUTA_JSON
```

Ejemplos de contratos (usar IDs reales archivados, no los marcadores):

```json
{"action":"search","provider":"ssrn","query":"futures intraday return predictability transaction costs","limit":1,"full_text":false}
```

```json
{"action":"import","provider":"arxiv","identifier":"ID_VERSIONADO"}
```

```json
{"action":"attach","source_id":"ID_METADATA","pdf":"RUTA_PDF_AUTORIZADO","identity_attested":true}
```

```json
{"action":"review","source_id":"ID_TEXTO","passage":"PASAJE EXACTO ARCHIVADO","methodology":"Interpretación revisada","limitations":"Límites explícitos","reviewer":"Identificador del revisor"}
```

assess requiere source_id y assessment con relation, differences, reviewer,
criteria, data_periods, limitations, findings. Cada criterio tiene points, reason y
citation (source_id/passage); categorías omitidas se registran desconocidas.
Cada período tiene start/end ISO y citation. Los hallazgos usan interpretation y
citation. El esquema validado y ejemplos ejecutables están en
paper_assessment.py y tests/test_paper_assessment_v5.py.

```json
{"action":"overlap","source_id":"ID_EVALUADO","start":"2025-01-01","end":"2025-12-31"}
```

Para revisión de un texto por Gemini dentro de una campaña: --candidate-source-id
ID_TEXTO junto con --scientific-contract. Para textos ya revisados: --source-id.
La API real requiere autorización y --allow-real-api. No se carga .env.

## Garantías y límites

La integridad de caché y planes se comprueba antes de consumir nueva investigación;
una corrupción pausa la ejecución. Los checkpoints existentes conservan estados
completados, rechazados, reintentables y desconocidos. El SDK sigue sin reintentos
ocultos adicionales; la aplicación aplica los presupuestos de 429/503.

Replay exige los hashes de Python y bibliotecas archivados; no se alteran resultados
antiguos para hacerlos coincidir. La muestra y el modelo OHLC limitan la evidencia.
El sistema no acredita automáticamente la veracidad de una interpretación, revisión
por pares, novedad mundial o rentabilidad. No hay trading ni servicio permanente
nuevo, y el equipo apagado no puede investigar.

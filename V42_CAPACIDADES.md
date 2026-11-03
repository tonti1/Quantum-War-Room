# V4.2 — Fuentes verificables e integración científica

Incremento sobre PR #5, dependiente de #4 y #3; ninguno se fusiona aquí.
Rama: `codex/v42-fuentes-verificables`. Fecha: 2026-11-02.

## Recorrido implementado

La interfaz de campañas permite activar V4, contrato científico y V4.2. El
curador busca hasta cinco referencias en arXiv/Crossref e importa identificadores
arXiv, DOI o SSRN (resueltos mediante DOI de Crossref). Cada versión conserva
autores, título, identificador, URL, hash de respuesta y texto. Las consultas
exitosas se archivan y reutilizan; no hay refresco automático de versiones.
Las peticiones nuevas tienen límite persistente de 20/24 h, separación mínima
de 3 s, timeout de 20 s y respuesta máxima de 2 MB. No consumen Gemini.

Una referencia puede tener solo metadatos, abstract, texto parcial o texto
completo disponible. Adjuntar un PDF exige confirmar manualmente su identidad;
no equivale a una comprobación editorial. Se reutiliza el extractor PDF existente
(25 páginas/18.000 caracteres), sin OCR ni acceso a paywalls. El revisor registra
un pasaje exacto, metodología examinada, limitaciones e identidad del revisor.
La revisión crea otra versión inmutable: no cambia el original. Las notas son
interpretaciones humanas, no una verificación semántica automática. Un pasaje
examinado nunca se etiqueta como revisión de todo el artículo.

La campaña fija hasta tres IDs revisados. Gemini recibe esos pasajes como datos
no confiables, propone `paper_extrapolation` con IDs autorizados o
`original_agent` sin atribuciones. Python valida el contrato antes de TRAIN,
ejecuta únicamente el AST autorizado y reutiliza el optimizador V4.1. Las fuentes
y sus límites quedan dentro del manifiesto offline. No se incorpora un segundo
motor ni se permite Python generado, eval o exec.

Se mantienen seis variantes de umbral/riesgo, tres regímenes TRAIN y costos
normales/duplicados, sensibilidad de parámetros y bootstrap de sesiones cuando
la muestra/resolución es suficiente. PF mínimo 1.20 y DD inicial 4% son filtros,
no certificados. Las candidatas TRAIN pasan por dos ventanas cronológicas
forward con parámetros congelados y embargo. El holdout final sigue sellado.
Strategy Vault conserva también rechazos y sus motivos; una entrada no implica
aprobación. La demo no fuerza resultados favorables.

El presupuesto de hipótesis y criterios se fija por hash del dataset TRAIN en
SQLite, incluso entre campañas. No puede aumentarse después de examinarlo.
Si existen contratos científicos anteriores con criterios diferentes, se rechaza
el nuevo protocolo y se requiere un dataset independiente. Cambiar el nombre
del archivo no cambia esta decisión. No se migran ni reescriben experimentos.

El supervisor y los checkpoints existentes ejecutan el recorrido. El monitor
muestra contratos, fórmulas, fuentes, estados, variantes, llamadas Gemini y
razones, además del diagnóstico de diversidad. La prueba integrada usa el SDK
Gemini simulado, dos ciclos, pausa/reanudación, Vault, manifiestos y replay.
El catálogo no hace solicitudes de red al mostrarse en Streamlit.

### Laboratorios A/B/C

La opción `scientific_labs` programa A (econometría), B (modelos alternativos y
descubrimiento simbólico) y C (extrapolación académica) de forma determinista
entre intentos/ciclos. No sustituye las familias de ejecución del backtester.
Cada contrato/manifiesto incluye laboratorio e ID de hipótesis; resultados y
rechazos mantienen esa atribución. El prompt de cada línea recibe exclusivamente
su memoria TRAIN, mientras el catálogo revisado es compartido. A/B exigen origen
original; C exige IDs revisados y origen de extrapolación. Una estructura AST ya
examinada por otro laboratorio no cuenta como una hipótesis nueva cambiando sus
parámetros. El presupuesto estadístico del dataset es compartido, no se triplica.

La prueba integrada y `demo_scientific_labs.py` usan un SDK Gemini simulado que
propone tres mecanismos distintos, ejecutan 18 variantes con el motor real,
pausan después del primer ciclo y reanudan hasta el tercero sin repetir llamadas.
Se verifica Vault, memoria segregada, fuente de C, replay y monitor Streamlit.
La recuperación demostrada es reentrada al supervisor; no se ha reiniciado
físicamente Windows. Las pruebas previas de checkpoints cubren interrupciones.

## Diversidad y límites científicos

Solo se consideran candidatas individualmente etiquetadas con forward favorable.
Para tres candidatas se exige estructura AST diferente (ignorando parámetros),
familias matemáticas distintas, al menos 40 sesiones alineadas y correlación
absoluta de PnL diario bajo costos dobles <=0.60, configurable antes de investigar.
Series constantes/no finitas y muestras insuficientes se rechazan. La búsqueda
se limita a 20 candidatas; no maximiza PnL de cartera. El resultado y las razones
quedan en checkpoints y Markdown. No abre el holdout ni activa una cartera.

Esta es una criba exploratoria: correlación baja y etiquetas distintas no prueban
independencia. Falta medir diversidad de señales, colas, dependencia condicional
y riesgo compartido. Reutilizar ventanas forward entre hipótesis sigue siendo
exploratorio. Bonferroni y bootstrap de bloques fijos dependen de sus supuestos;
no resuelven toda búsqueda adaptativa ni exposiciones externas o datasets casi
iguales con hashes distintos. El presupuesto no puede borrar conocimiento previo.

## Verificación realizada

- Consultas reales, aisladas de la base de producción: SSRN 2440866, *Market
  Intraday Momentum*, Gao/Han/Li/Zhou; arXiv 0903.0474, *A note on the stationary
  bootstrap's variance*, Daniel J. Nordman. Se recibieron metadatos y abstracts.
  No se revisaron sus textos completos ni se derivó una estrategia de ellos.
- Auditoría offline de esas fuentes: 2 registros íntegros, 0 revisados.
- Demo con fuente explícitamente sintética: 2 hipótesis, estado COMPLETADO,
  0 llamadas API. Auditoría: 2 versiones íntegras, 1 pasaje sintético revisado.
- Pruebas focalizadas: 23 aprobadas; se agregan pruebas de caché persistente,
  corrupción de fuentes, PDF parcial, versión arXiv, citas no autorizadas,
  presupuesto entre campañas, diversidad, supervisor y Streamlit AppTest.
- Resultado final de suite, replay y CI: véase CONTINUAR_DESDE_AQUI.md y el PR.
  El fallo de una ejecución intermedia por editar código durante pytest se
  conserva en audit/v42-full.txt; no se desactivó la verificación de versiones.

## Comandos Windows

```powershell
cd D:\tradingBot
.\.venv\Scripts\python.exe -m pytest -q -ra
.\.venv\Scripts\python.exe discovery_v4.py --demo audit/demo-v42-nueva --papers
.\.venv\Scripts\python.exe paper_audit.py --db audit/demo-v42-nueva/state.db --output audit/demo-v42-nueva/fuentes.md
.\.venv\Scripts\python.exe demo_scientific_labs.py --demo audit/demo-labs-nueva
```

La carpeta demo y el informe deben ser nuevos. La demo usa OHLC sintético,
fuente sintética y generador local, no Gemini ni datos de producción. Para replay,
usar un ID de `experiment_manifests` de esa base de demostración:

```powershell
.\.venv\Scripts\python.exe reproduce.py export audit/demo-v42-nueva/state.db ID_EXPERIMENTO audit/bundle-v42-nuevo
.\.venv\Scripts\python.exe reproduce.py run audit/bundle-v42-nuevo/manifest.json --report audit/replay-v42-nuevo.md
```

El replay exige las mismas versiones del motor y dependencias. Los Markdown son
compatibles con Obsidian; no se sobrescriben reportes históricos ni se publica
audit/, bases o bundles. La auditoría usa SQLite en modo solo lectura.

## Pendiente explícito

1. Los laboratorios funcionan como líneas secuenciales dentro del supervisor;
   faltan colas/procesos independientes y presupuestos CPU separados. No son
   tres agentes concurrentes ni prueban independencia de sus señales.
2. Investigación bibliográfica totalmente autónoma y crítica de texto completo.
   Ahora existe búsqueda/importación supervisada y selección de pasajes; no un
   agente que compruebe por sí mismo toda la metodología del paper.
3. Exploración numérica de todos los parámetros internos del AST y política
   formal de agotamiento/cambio de familia. La variación actual es umbral/riesgo;
   Gemini puede generar AST nuevos y recibe únicamente memoria TRAIN.
4. Walk-forward con reentrenamiento móvil anidado, evaluación externa independiente
   y una cartera de tres estrategias bajo reglas compartidas. Las dos ventanas
   actuales son validación cronológica con parámetros congelados.
5. Límites CPU duros y acumulativos entre reinicios. El límite actual es
   cooperativo por invocación; no es aislamiento del proceso.
6. El reporte de diversidad se escribe después del checkpoint del ciclo; una
   interrupción en ese punto puede dejar su Markdown ausente. Los resultados
   permanecen y el monitor lo reconstruye desde checkpoints.
7. No se ha demostrado una candidata NQ rentable, ni un recorrido positivo
   con evidencia científica suficiente hasta una cartera. Rechazar las hipótesis
   de la demo es un resultado válido. Los tests de transiciones favorables usan
   fixtures; no sustituyen evidencia financiera independiente.

APIs utilizadas: [Crossref REST](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)
y [arXiv API](https://info.arxiv.org/help/api/user-manual.html).

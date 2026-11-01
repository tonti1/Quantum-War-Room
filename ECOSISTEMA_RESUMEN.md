# Quantum War Room — Manual del ecosistema V3.2

## Misión
Laboratorio de investigación cuantitativa local para diseñar y contrastar **hasta tres familias** de estrategias intradiarias Nasdaq NQ/MNQ como proxy de una cuenta simulada de FundingPips Zero de $100K. Utiliza **Gemini por API**, no una IA instalada localmente y no depende de MetaTrader 5 en ejecución. Las pruebas NO colocan órdenes reales ni garantizan encontrar una estrategia rentable.

## Componentes
1. **Streamlit:** Centro de comando, Configuración, Memoria y bitácoras, Strategy Vault. Datos verificados y estados en pantalla. Guardado explícito de preferencias en `ui_preferences.json`.
2. **Director (`worker.py`)**: crea/ejecuta misiones con máximo de intentos, cuota API y duración. Admite pausar, reanudar o cancelar de forma cooperativa.
3. **Curador de datos (`core.py`)**: importa CSV de MT5, Yahoo o NQ continuo comunitario; convierte fechas/UTC, permite M1/M5/M15/M30 y audita sesiones y hash del archivo. Un archivo largo puede combinar proveedores y no equivale al CFD real.
4. **Investigador Gemini (`gemini_propose`)**: una llamada de modelo por lote de hipótesis, no catorce LLM independientes. Recibe contexto de desarrollo y fallos previos, recibe texto de una publicación seleccionada y devuelve JSON con señales admitidas y su justificación. Límites y cuotas se respetan.
5. **Estrategas A, B y C (`engine.py`)**: tendencia, reversión y ruptura/adaptación académica. Contienen trece lógicas matemáticas auditables, con reglas de entrada al **open de la vela siguiente** a la señal. No ejecutan Python generado por Gemini.
6. **Optimizador Python (`optimizer.py`, `quant_research.py`)**: explora parámetros y multiplicadores de riesgo, con semillas reproducibles y sin gasto adicional de Gemini.
7. **Prefiltro multirrégimen (`strategy_screen.py`)**: para datasets largos evalúa 4 ventanas preseleccionadas temporalmente, tres familias por separado, costos base y duplicados; rechaza según PF, PnL, drawdown, brechas y dispersión temporal. Ventanas cortas no se presentan como certificación.
8. **Auditor de FundingPips (`engine.py`)**: simula de forma aproximada drawdown diario/trailing y riesgo compartido; **no reproduce todas las reglas de retiro ni ticks**.
9. **Validador (`walkforward.py`, `validation_plan.py`)**: reentrena solo en pasado y prueba siguiente periodo; a continuación, el holdout final se abre exclusivamente si hay evidencia previa suficiente. Nunca se usa para optimizar la misma versión.
10. **Monte Carlo (`engine.py`)**: simulación exploratoria con resultados diarios suficientes, individual y conjunta cuando hay candidatas. No estima la probabilidad real de retiro hasta modelar todas las reglas.
11. **Strategy Vault (`research_registry.py`, `vault_page.py`)**: guarda especificación exacta, hash del dataset, supuestos de ejecución, riesgos seleccionados, hipótesis, falsación, decisiones, descartes y evidencia OOS separada. Tiene comparador de dos/tres estrategias **solo exploratorio en TRAIN**.
12. **Memoria (`research_memory.py` + SQLite)**: transfiere a nuevas propuestas un resumen acotado de experimentos anteriores y lecciones de TRAIN. No reentrena los pesos del modelo.
13. **Relator/Obsidian (`research_reports.py`)**: informes académicos Markdown, metodología, límites, fuentes y cronología UTC de cada test. Guarda conversaciones reales de Gemini como registro de llamadas, y eventos del orquestador por separado.

## Flujo completo
1. Usuario guarda configuración, selecciona dataset y lanza misión.
2. Director comprueba la cobertura real y reserva un segmento final holdout por **sesiones completas**.
3. Gemini propone A/B/C y Python genera variantes de parámetros.
4. Las señales se prueban primero por separado sobre ventanas TRAIN de distintos regímenes.
5. Python compara riesgos, PF ≥1.20, costos ×2, drawdown máximo, brechas y cobertura de ventanas.
6. Cada experimento se guarda en Strategy Vault, también los rechazados.
7. Si falla el prefiltro: se omiten pruebas costosas, se guardan razones y se prueba la siguiente hipótesis dentro del presupuesto.
8. Si pasa: se prueba robustez sobre TRAIN más amplio y, luego, walk-forward condicionado.
9. Solo si walk-forward tiene evidencia preliminar favorable se permite el **holdout final sellado** (una prueba).
10. Se generan gráficas, métricas, cronología, informes en SQLite/Obsidian, y un veredicto que puede ser **insuficiente**.

## Qué comparten los agentes
- Comparten una misión, configuración, dataset verificable, historial SQLite y referencias de hipótesis.
- Sólo una llamada Gemini produce propuestas por lote. La mayoría de los otros “agentes” son **motores Python con funciones especializadas**, no conversaciones independientes de modelos.
- Las lecciones y errores de TRAIN pueden incluirse en el prompt siguiente. OOS/holdout nunca deben usarse para ajustar parámetros de esa misma investigación.
- Obsidian es un **archivo documental**; SQLite es la memoria de trabajo. Guardar documentos no equivale a que Gemini los lea todos ni a aprendizaje automático.

## Cómo se mide éxito
**No** por completar el 100% de intentos. Una candidata debe superar: PF neto ≥1.20, beneficio neto positivo, sensibilidad a costos, drawdown y brechas, consistencia multirrégimen, walk-forward y holdout. Para operar un CFD real faltaría verificar símbolo, spreads, lote y datos ticks con la cuenta objetivo. No hay garantía de encontrar tres estrategias con ventaja.

## Estado de la versión
La V3.2 funciona como laboratorio **exploratorio**. Todavía no simula íntegramente elegibilidad real de retiro de FundingPips Zero, no importa ticks Bid/Ask en un motor tick-a-tick, y no descubre automáticamente estrategias arbitrarias a partir de SSRN.

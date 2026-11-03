# V4.3 — Investigación y validación cuantitativa anidada

Rama codex/v43-validacion-anidada, basada en PR #6 (7962a06). No se fusiona
ningún PR ni se autoriza trading o apertura del holdout.

## Implementado

nested_walkforward.py aplica dos folds expansivos dentro del TRAIN de V4.2:
50% y 75% para entrenamiento, bloque siguiente para evaluación externa. Cortes
por sesiones, sin mirar PnL, y embargo de una sesión. Cada entrenamiento tiene
selección interna cronológica 65%/35%, también con embargo. Se prueban seis
variantes de umbral/riesgo, costos normales/dobles en ambos segmentos. La elección
maximiza el peor PnL neto dividido por drawdown (suelo 0.5) menos complejidad AST.
Exige PF >=1.20, PnL positivo, DD configurable inicialmente 4%, muestra, riesgo y
al menos tres variantes admisibles. La evaluación externa añade bootstrap y
multiplicidad: contrato con 80 comparaciones planificadas por hipótesis (72
internas, cuatro externas anidadas y cuatro forward posteriores). La
resolución Monte Carlo insuficiente rechaza; nunca se rebajan controles.

La variante se congela antes de evaluar cada bloque externo. Finalmente se
repite la selección interna sobre todo TRAIN para el refit. Observaciones
pasadas pueden incorporarse al fold siguiente; los resultados externos no se
usan como score de selección ni entran en prompts. El refit no constituye
validación independiente. Las dos ventanas forward V4.2 siguen aparte, con
parámetros congelados; el holdout final permanece sellado.

Runner, laboratorios A/B/C, supervisor, checkpoints, ledger, Vault y manifiestos
se reutilizan. Streamlit permite activar el protocolo antes de crear campaña.
La prueba interrumpe el tercer backtest y reanuda sin repetir los dos confirmados
ni la propuesta Gemini; comprueba replay y preservación de resultados.

## Fuentes académicas

academic_retrieval.discover busca/importa hasta tres referencias por invocación
(dos en UI), con caché persistente. SSRN usa búsqueda Crossref prefijo 10.2139.
Cuota compartida metadata/PDF: 20 peticiones/24h, intervalo mínimo 3s y exclusión
mutua local. Una pausa conserva el trabajo archivado; reejecutar reutiliza caché.

Para arXiv recupera PDF público del identificador/version oficial, HTTPS con
redirecciones restringidas, timeout 30s, máximo 15MB. Extrae hasta 200 páginas y
300.000 caracteres; marca truncamiento. Otros editores requieren PDF autorizado
aportado por el usuario. No se evaden paywalls ni se redistribuyen documentos.
Texto disponible no equivale a metodología revisada: las nuevas versiones tienen
review=null y C sigue requiriendo pasajes exactos examinados. No se inventan
metodologías ausentes ni se declaran réplicas.

Verificación real aislada: arXiv 0903.0474v1, A note on the stationary bootstrap's
variance: 12/12 páginas extraídas, sin truncamiento, sin revisión científica.
Términos oficiales: https://github.com/arXiv/arxiv-docs/blob/develop/source/help/api/tou.md

## Preparación de cartera

portfolio_research.prepare combina la criba estructural/familias/PnL de V4.2 con
señales alineadas (mínimo 200 barras, correlación absoluta <=0.8) y operaciones
(mínimo 8 por estrategia, Jaccard <=0.5). Los umbrales quedan prerregistrados.
Solo candidatas individualmente favorables en forward alimentan este diagnóstico
del supervisor. Pesos iguales fijos; no optimización sobre resultados forward.

No prueba independencia: Jaccard detecta operaciones idénticas, no cualquier
solapamiento; la correlación no descarta colas o dependencia no lineal. Drawdown
agregado a cierre diario no equivale a riesgo intradía ni certificación FundingPips.
El módulo prepara análisis, no ejecuta cartera ni abre holdout.

## Demostración Windows

```powershell
cd D:\tradingBot
.\.venv\Scripts\python.exe -m pytest -q -ra
.\.venv\Scripts\python.exe demo_scientific_labs.py --demo audit/demo-v43-nueva --nested
.\.venv\Scripts\python.exe paper_audit.py --db audit/demo-v43-nueva/state.db --output audit/demo-v43-nueva/auditoria.md
```

Carpeta nueva obligatoria. OHLC sintético, Gemini simulado, A/B originales y C
con fuente sintética explícita. demonstration.json, sources.md y replay.md guardan
la evidencia. Resultados finales de pruebas/CI en CONTINUAR_DESDE_AQUI.md y PR.

## Pendiente y límites

- Examen académico de pasajes todavía supervisado; no revisión autónoma fiable
  de todo el artículo. La descarga no atribuye comprensión científica.
- Optimización limitada a umbral/riesgo, no todos los parámetros internos del AST.
- Laboratorios secuenciales; CPU cooperativa, no aislamiento duro. Parser PDF no
  aislado. Cuota local por base, no coordinación entre instalaciones.
- Dos cortes externos y un corte interno: faltan sensibilidad de bloque/embargo,
  control adaptativo completo y evidencia independiente prospectiva. El bootstrap
  sigue siendo exploratorio bajo sus supuestos. Hashes no detectan todos los
  datasets casi iguales ni borran exposición previa.
- Falta cartera con equidad intradía, dependencia condicional/colas y reglas
  compartidas completas. No se han hallado tres estrategias independientes.
- No se prueban históricos reales para evitar nueva exposición del conjunto de
  investigación. Tampoco se reinició Windows físicamente.
- No se declara rentabilidad ni producto final.

## Cierre de regresiones (2026-11-03)

El presupuesto de multiplicidad incluye 80 evaluaciones por hipótesis: 72
internas, cuatro anidadas externas y cuatro forward posteriores. Una muestra
insuficiente en cualquier fold se registra como rechazo científico antes de
backtests, no como error técnico que pause toda la investigación. La regresión
verifica misión COMPLETADO, motivo explícito y cero manifiestos/backtests nuevos.

# Continuar Quantum War Room V4.3

Fecha: 2026-11-03. Rama: codex/v43-validacion-anidada.
Base PR #6, SHA 7962a06. PR #3–#6 siguen en borrador, sin fusionar y con CI
aprobado al verificarlos. No escribir en main ni fusionar sin autorización.

## Trabajo conservado e implementado
- Walk-forward anidado dentro de TRAIN: dos folds externos expansivos, selección
  interna cronológica, embargo, variantes fijas, costos dobles, PnL/DD/complexidad,
  sensibilidad y bootstrap. Contrato con 80 evaluaciones por hipótesis incluyendo
  validación posterior. Los resultados externos no se envían a prompts.
- Reanudación con backtests confirmados intactos; muestra corta se rechaza antes
  de backtests, no pausa como error técnico.
- Recuperación acotada/caché de fuentes, SSRN vía Crossref, PDF público arXiv
  versionado, extracción y niveles de evidencia. No publicación de PDFs.
- Preparación de cartera: estructura, PnL, señales alineadas y operaciones;
  sin abrir holdout ni ejecutar cartera/trading. No certifica independencia.
- Streamlit, laboratorios A/B/C, Vault y replay existentes integrados.

## Evidencia
Suite anterior a ajustes: 203 passed, 1 skipped, 171.91 s.
Suite con multiplicidad 80: 203 passed, 1 skipped, 199.90 s.
Focalizadas: 6 passed, 47.62 s; regresión final de muestra: 3 passed, 7.63 s.
Suite final: 204 passed, 1 skipped, 196.04 s; audit/v43-publish-tests.txt.
Skip local por reportlab ausente; CI lo instala.
Demo final: audit/v43-publish-demo, generador Gemini simulado. Consultar
 demonstration.json, sources.md y replay.md. Demo final verificó tres
ciclos A/B/C, pausa tras ciclo 1, 228 backtests/manifiestos, 54 variantes internas, replay idéntico y holdout null.
No consumir API real ni usar bases originales para repetir estas pruebas.

Recuperación real aislada ya comprobada, no repetir innecesariamente:
arXiv 0903.0474v1, 12/12 páginas, sin truncamiento, review=null.
Auditoría: 2 registros íntegros, 0 revisados. No se examinó su metodología ni
se atribuyó una estrategia al artículo. Conservación: 368 originales sin cambios
SHA-256; ningún archivo nuevo en data/reports. audit/v43-preservation.json.

## Publicación y continuación
PR #7: https://github.com/tonti1/Quantum-War-Room/pull/7
Commit funcional 9551acb. Apilado sobre codex/v42-fuentes-verificables (#6), en borrador.
Enlace exacto: audit/v43-published-pr.json. Verificar CI Windows/Linux del SHA
final publicado; el CI de las ramas base no lo sustituye. No fusionar.

Pendientes: revisión científica autónoma de texto completo; búsqueda adaptativa
rigurosa; optimización interna más amplia del AST; aislamiento CPU/PDF; colas
concurrentes; dependencia de colas/solapamiento temporal, equidad intradía y
reglas completas de cartera. No hay tres estrategias independientemente
validadas ni rentabilidad demostrada. Detalles: V43_VALIDACION.md.

```powershell
cd D:\tradingBot
git status --short --branch
git log -5 --oneline
.\.venv\Scripts\python.exe -m pytest -q -ra
.\.venv\Scripts\python.exe demo_scientific_labs.py --demo audit/demo-v43-nueva --nested
.\.venv\Scripts\python.exe paper_audit.py --db audit/demo-v43-nueva/state.db --output audit/demo-v43-nueva/auditoria.md
```
Carpetas/informes nuevos. No modificar Python mientras ejecuta pytest/demo:
el manifiesto comprueba la huella de todas las fuentes. No leer .env ni publicar
SQLite/históricos/bundles/reportes privados. Los históricos reales no se han
backtesteado en esta etapa para no añadir exposición al conjunto de investigación.

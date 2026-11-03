# Continuar Quantum War Room V4.2

Fecha: 2026-11-02. Rama: codex/v42-fuentes-verificables.
Base: codex/v41-investigador-cuantitativo, PR #5, SHA a3e64a3.
Dependencias PR #4 y #3. Los tres siguen en borrador, sin conflictos y con CI
aprobado al verificarlos. No se fusionó nada ni se escribió en main.

## Implementado y comprobado
- Fuentes arXiv/Crossref/SSRN-DOI: consulta acotada, caché persistente, versiones
  inmutables, pasajes verificables y niveles metadata/abstract/parcial/completo
  disponible. No confundir disponibilidad con revisión integral.
- Extrapolaciones con IDs revisados dentro del contrato y manifiesto offline.
  Auditoría Markdown solo lectura: paper_audit.py.
- Laboratorios A/B/C secuenciales, origen validado y memoria TRAIN separada;
  contratos, fórmulas, resultados y rechazos atribuidos. Catálogo compartido.
  Presupuesto de múltiples pruebas compartido por dataset, no reiniciable por
  campaña. Copias parametrizadas entre laboratorios rechazadas.
- Supervisor, checkpoints, Vault y Streamlit reutilizados. Monitor muestra
  contratos/fuentes/laboratorio. Criba de diversidad forward sin abrir holdout.
- AGENTS.md y V42_CAPACIDADES.md describen garantías y límites.

## Evidencia real
Suite estable final: 197 passed, 1 skipped (reportlab ausente), 138.64 s.
Log: audit/v42-labs-release.txt. Focalizadas finales: 11 passed, 16.25 s.
Suite previa a laboratorios: 193 passed, 1 skipped. Primera ejecución intermedia
falló porque se editaron fuentes durante pytest; luego se repitió sin ediciones,
sin cambiar ni desactivar las pruebas de integridad.

Demo: audit/v42-labs-demo/demonstration.json. Tres ciclos A/B/C, tres llamadas
SDK simuladas, cero reales, 18 variantes y 108 manifiestos/backtests. Pausa tras
ciclo 1 y reanudación hasta 3; nueva reentrada no repite solicitudes. Estado
PAUSADA por presupuesto, holdout null. Tres entradas Vault con sus veredictos;
no se encontraron ni se forzaron tres estrategias rentables.
Replay: operaciones, PnL, drawdown, PF y resultado completo idénticos.
Streamlit verificado mediante AppTest, no mediante navegación manual.
Auditoría de fuente sintética: 2 versiones, 1 revisada, integridad correcta.
Consultas reales SSRN 2440866 y arXiv 0903.0474: solo metadata/abstract;
auditoría íntegra, 0 pasajes revisados. No revisión de esos papers completos.
Conservación: 368 originales state.db/data/reports sin cambios SHA-256;
ningún archivo nuevo en data/reports. Artefactos y bases demo solo en audit/.

## Publicación
PR #6 en borrador: https://github.com/tonti1/Quantum-War-Room/pull/6
Commit funcional a207558; base rama de PR #5. Consultar enlace
exacto en audit/v42-published-pr.json. Verificar CI Windows/Linux del SHA final
(publicado en el PR); no sustituirlo por el CI de sus padres. No fusionar.

## Pendiente, sin declarar V4.2 finalizada
- Lectura/crítica autónoma de metodología completa, verificación editorial de PDF.
- Exploración de parámetros internos de AST, política formal de agotamiento de
  familias. Hoy optimiza umbral/riesgo; Gemini puede proponer estructuras nuevas.
- Laboratorios concurrentes/colas independientes y CPU acumulativa con límites
  duros. Hoy son líneas secuenciales y CPU cooperativa por invocación.
- Walk-forward móvil anidado. Hoy dos ventanas forward con parámetros congelados,
  exploratorias cuando se reutilizan entre hipótesis.
- Diversidad de señales, colas y dependencia condicional, cartera conjunta y
  reglas compartidas. Correlación baja no prueba independencia. Holdout sellado.
- Control adaptativo completo y exposición a datasets similares con otro hash;
  bootstrap/Bonferroni actuales son exploratorios bajo supuestos.
- Materializar de nuevo Markdown de diversidad si se interrumpe después del
  checkpoint de ciclo; los resultados quedan intactos y el monitor los reconstruye.

## Próximos comandos (carpetas e informes nuevos)
```powershell
cd D:\tradingBot
git status --short --branch
git log -5 --oneline
.\.venv\Scripts\python.exe -m pytest -q -ra
.\.venv\Scripts\python.exe demo_scientific_labs.py --demo audit/demo-labs-nueva
.\.venv\Scripts\python.exe paper_audit.py --db audit/demo-labs-nueva/state.db --output audit/demo-labs-nueva/auditoria-adicional.md
```
Para estudiar la demo: demonstration.json, sources.md y replay.md dentro de su
carpeta. No ejecutar campañas reales ni leer .env. No editar Python mientras
pytest/demo ejecuta: la huella incluye todas las fuentes del motor.

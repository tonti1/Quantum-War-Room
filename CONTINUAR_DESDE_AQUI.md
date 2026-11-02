# Continuar Quantum War Room: integración V4

Fecha: 2026-11-02. Rama: codex/integracion-descubridor-v4.
Base: feat/descubrimiento-matematico-v4, commit 55f1da3, PR #3.
PR #3 verificado: CI Windows/Linux aprobado, mergeable=true/clean, borrador.
No se fusionó. Esta etapa requiere PR encadenado sobre la rama del #3, no main.
No modificar datos reales, credenciales, históricos ni reportes existentes.

## Completado
Commit funcional b430c2a. Supervisor despacha runner V4 mediante v4_pipeline.
Selector y monitor Streamlit; estados persistentes de hipótesis, TRAIN, candidata,
forward congelado, evidencia favorable/rechazada/insuficiente y Vault.
Optimizador de seis variantes por hipótesis, costos normales/dobles, PF mínimo1.20.
TRAIN y dos ventanas forward separados por sesiones y embargo; holdout final sellado.
Memoria entre misiones solo TRAIN/rechazos. Resultados forward no vuelven al modelo.
Exposición TRAIN previa registrada bloquea falsa etiqueta OOS sobre las mismas fechas.
Recuperación de bloqueo SQLite y 429 acotada, checkpoints y contadores conservados.

## Evidencia final
168 passed, 1 skipped (reportlab ausente), 96.82 s.
Log ignorado: audit/v4-integrated-release-verified.txt.
14 pruebas nuevas de integración, incluidos AppTest Streamlit, dos ciclos con
SDK simulado, bloqueo SQLite, 429, pausa/reanudación, proceso terminado entre
backtests, preservación de manifiestos y ledger, separación temporal y memoria.
Demo: audit/v4-integrated-final, dos hipótesis, COMPLETADO, cero API real.
Replay offline: audit/v4-integrated-replay.json.
Cinco comparaciones exactas aprobadas; las dos hipótesis demo se rechazaron en TRAIN.
SHA-256 de 368 archivos originales: ninguno modificado, incluidos state.db,
históricos y reportes. Índice revisado: 119 archivos sin incidencias.
Informe completo: V4_INTEGRACION.md. No se ejecutó la campaña real.

## Próximos objetivos
1. Revisar nuevo PR borrador y CI Windows/Linux de su último SHA. No fusionar.
2. Si se aprueba #3, retarget del PR encadenado a main y nueva revisión de CI.
3. Protocolo prerregistrado y control de búsqueda múltiple antes de interpretar
   forward como evidencia independiente; exposición externa no verificable aquí.
4. Selección definitiva de tres candidatas y cartera: NO implementada en esta etapa.
5. Aislamiento por proceso/CPU/memoria; ampliar búsqueda paramétrica solo con
   pruebas de causalidad y sin abrir el holdout para desarrollo.

```powershell
cd D:\tradingBot
git status --short --branch
git log -4 --oneline
.\.venv\Scripts\python.exe -m pytest -q -ra
.\.venv\Scripts\python.exe discovery_v4.py --demo audit/demo-integrada-nueva --pipeline
```
La carpeta demo debe ser nueva. No publicar SQLite, bundles ni audit/.
No ejecutar scripts de limpieza contra state.db.

## Publicación
PR #4 borrador: https://github.com/tonti1/Quantum-War-Room/pull/4
Base del PR: feat/descubrimiento-matematico-v4 (PR #3 sigue sin fusionar).
Commits de integración: b430c2a y 668eef3; consultar git log para documentación posterior.
CI del PR #4 pendiente de resultado remoto al publicar; no asumir aprobado.

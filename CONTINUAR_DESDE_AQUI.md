# Continuar Quantum War Room V4

2026-11-02. Rama: feat/descubrimiento-matematico-v4.
Base 498e272: PR #2 integrado con aprobación previa y CI Windows/Linux aprobado.
No fusionar V4 sin autorización. No modificar main, credenciales ni datos reales.

## Completado
AST seguro, intérprete, integración con engine/symbolic_formulas; runner TRAIN
acotado, memoria, Vault y replay. Reparación académica de modos formula válidos.
Rechazos Gemini persistidos sin reenvío; cancelación local antes del envío
recuperable. Dos reintentos persistentes para bloqueos SQLite. Errores graves
conservan misión. No abrir holdout ni combinar tres candidatas solo TRAIN.
Conservado import get_job local de campaign_page.py. Primer hito: 9cb6dbd;
consultar git log para commits posteriores. Informe: V4_AUDITORIA.md.

## Evidencia
154 passed, 1 skipped (reportlab ausente), 77.43 s. Sin fallos.
audit/v4-repair-release-final.txt; demo audit/v4-final-demo, dos hipótesis y cero API.
audit/v4-final-replay.json: cinco comprobaciones exactas aprobadas.
Tres ciclos con worker real, SDK simulado, rechazo, 429 y reinicio sin reenvíos.
No se reanudó la campaña real ni se alteró su configuración.

## Próximos objetivos
1. Revisar PR borrador y CI Windows/Linux del SHA actual. No fusionar.
2. Desplegar corrección antes de reanudar campaña real en sesión autorizada.
3. Integrar runner dedicado V4 con UI/supervisor; probar cortes durante su
   optimización y deduplicación entre misiones equivalentes.
4. Promoción OOS independiente, prerregistrada, control de búsqueda múltiple;
   después cartera de tres candidatas individualmente validadas.
5. Aislamiento por proceso/CPU/memoria y auditoría matemática de unidades.

```powershell
cd D:\tradingBot
git status --short --branch
git log -5 --oneline
.\.venv\Scripts\python.exe -m pytest -q -ra
.\.venv\Scripts\python.exe discovery_v4.py --demo audit/demo-nueva
```
No publicar audit/, bundles, SQLite ni históricos. No ejecutar limpieza.

## Publicación
PR #3 en borrador: https://github.com/tonti1/Quantum-War-Room/pull/3
Commits funcionales: 9cb6dbd y 9bec027, subidos a origin. Sin fusionar.
Comparación SHA-256 de 368 archivos originales: ninguno modificado (incluye
state.db, data/ y reports/). Índice revisado: 116 archivos, sin incidencias.
CI del PR #3 iniciada; comprobar su estado remoto antes de aprobar.

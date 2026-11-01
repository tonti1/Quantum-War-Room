# Continuar Quantum War Room

Rama: feat/persistencia-reproducibilidad. PR #2, borrador; no fusionar.
Se conservan los commits y checkpoints anteriores. No se modificó main.

## Implementado
Migraciones iniciales y checkpoints de campañas; archivo inmutable de nuevos
backtests con contexto de misión; identidad determinista y entradas/resultados
archivados; confirmación atómica de manifiesto/checkpoint/ledger/contadores;
CLI offline con verificación de integridad/versiones; comparación de operaciones,
PnL, drawdown, profit factor y resultado completo; informe Markdown para Obsidian.
Ver REPRODUCIBILIDAD.md para comandos, restricciones y límites exactos.

## Evidencia
Etapa inicial: 13 pruebas focalizadas aprobadas. Primera suite: 126 aprobadas,
1 omitida (reportlab). Pruebas de reproducción ampliadas: 9 aprobadas.
Resultado final completo: audit/replay-release-tests.txt, archivo local ignorado.
Conservación comprobada en modo solo lectura: 285 archivos originales y registros
de 17 tablas intactos; integrity_check=ok. No se migró la base real.
Pruebas cubren alteración de datos/manifiesto, datos ausentes, versión incompatible,
replay sin red, CLI en proceso separado, discrepancias de resultados y rollback
atómico. No se abrió ni reprodujo el holdout final.

## Próximo trabajo
- Deduplicar datasets por contenido y medir almacenamiento/rendimiento de campañas.
- Migraciones completas del bootstrap legacy y recuperación fina de reportes.
- Aislar contexto por proceso/hilo; permisos de holdout explícitos independientes
  de etiquetas de etapa; firma/autenticidad de bundles si se distribuyen.
- Verificar CI remota Windows/Linux; no confundir configuración con jobs aprobados.
- Protocolo estadístico prerregistrado y diseño de fórmulas seguras ya documentado.

```powershell
cd D:\tradingBot
& D:\Git\cmd\git.exe status --short --branch
& D:\Git\cmd\git.exe log -5 --oneline
.\.venv\Scripts\python.exe -m pytest -q tests/test_experiment_replay.py
.\.venv\Scripts\python.exe -m pytest -q -ra
```
No ejecutar scripts de limpieza contra state.db. Usar bases temporales para pruebas.
No exportar datos privados al repositorio. experiments/ y audit local están ignorados.

Resultado final confirmado: 128 passed, 1 skipped (reportlab), 54.88 s. Sin pruebas fallidas. Código: commit 78e287d.

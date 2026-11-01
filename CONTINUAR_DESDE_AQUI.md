# Continuación: checkpoints de campañas

Rama: feat/persistencia-reproducibilidad. No modificar main.
Se conservaron los commits a676df2 y 3a055f4 y el trabajo anterior.

## Implementado en esta etapa
- Creación de misión, asociación a campaña y checkpoint en una transacción.
- Confirmación idempotente del ciclo, incremento de solicitudes y liberación de misión en una transacción.
- Propuestas Gemini persistidas por misión/intento. Una respuesta confirmada se reutiliza.
- Una petición con resultado desconocido tras una caída NO se reenvía automáticamente.
- 429 explícito permite reintentar, conservando el presupuesto de la misión.
- Persistencia de trials idempotente; un resultado diferente para el mismo intento se rechaza sin sobrescribirlo.
- Pruebas de rollback, fallos de asociación, muerte de subproceso y reinicio después de commit.

## Evidencia
Etapas previas: 16 pruebas focalizadas, después 116 y 117 aprobadas en la suite.
Resultado final: consultar audit/checkpoint-release-tests.txt (registro local ignorado).
Conservación: audit/preservation.json confirma 285 archivos originales intactos,
17 tablas sin filas originales perdidas/modificadas y SQLite integrity_check=ok.
La comprobación abrió la base real en modo de solo lectura; no se migró.

## Límites importantes
No existe garantía exactly-once para servicios externos sin idempotencia del proveedor.
Un resultado Gemini desconocido requiere conciliación manual; no borrar su checkpoint
para forzar otro envío. Las solicitudes iniciadas antes de esta versión carecen de esa
protección retrospectiva. No se configuró el inicio automático de Windows: reanudar
la campaña desde la interfaz o ejecutar autonomous_campaign.py ID tras reiniciar.
Un cálculo incompleto puede repetirse; no se duplican trials confirmados ni ciclos.
Las exportaciones de archivos no son una transacción junto con SQLite; si el proceso
muere después del commit pero antes del reporte, puede requerirse regenerar el reporte.
Las pruebas simulan muerte de procesos, no un corte físico de energía de Windows.

## Próximos objetivos (NO implementados)
Manifiestos reproducibles, reproducción offline, ledger completo de todos los backtests,
checkpoint fino de inspección y regeneración automática de reportes pendientes.
Mantener el diseño de fórmulas en DISENO_FORMULAS_SEGURAS.md como propuesta, no ejecución.
CI Windows/Linux está configurada; comprobar los jobs remotos antes de afirmar que pasan.

## Comandos
```powershell
cd D:\tradingBot
& D:\Git\cmd\git.exe status --short --branch
& D:\Git\cmd\git.exe log -5 --oneline
.\.venv\Scripts\python.exe -m pytest -q tests/test_campaign_checkpoints.py
.\.venv\Scripts\python.exe -m pytest -q -ra
```
No ejecutar scripts de limpieza ni migrar state.db para probar. Usar fixtures temporales.
El PR debe permanecer en borrador y sin fusionar. El helper local ignorado
 audit/persistence_pr_local.py usa autenticación Git en memoria sin exponer credenciales.

Resultado final confirmado: 119 passed, 1 skipped (reportlab), 36.64 s. Ninguna prueba fallida.

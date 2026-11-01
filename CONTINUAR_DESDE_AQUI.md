# Continuación de persistencia y reproducibilidad

Rama: `feat/persistencia-reproducibilidad`. No cambiar main ni sobrescribir los
archivos existentes. La misión no está completa y aún no se ha creado su PR.

## Etapa verificada

Se inspeccionaron los seis archivos existentes: core.py, schema_migrations.py,
tests/test_versioned_migrations.py, .github/workflows/tests.yml,
PERSISTENCIA_ESTADO.md y DISENO_FORMULAS_SEGURAS.md.

Suite completa: **111 passed, 1 skipped**, 141.42 segundos. El skip es reportlab
ausente. Evidencia local: audit/persistence-tests.txt. Migraciones probadas en
bases temporales; ninguna base real fue migrada. Primer commit guarda el esquema
aditivo, pruebas, CI y diseño. Las tablas nuevas siguen sin integración funcional.

## Siguiente etapa: resultados y manifiestos

1. Inspeccionar engine.backtest/_backtest_impl, core.increment_backtests,
   research_registry.record_test_backtest y autonomous_campaign._run.
2. Diseñar identidad idempotente por operación lógica, no solo por parámetros:
   campaña/misión/intento/etapa/familias y hash de entradas. Conservar ejecuciones
   intencionadamente repetidas como operaciones distintas.
3. Almacenar frames normalizados por contenido sin perder precisión float ni
   timestamps. Manifestar entrada, código/dependencias, fórmulas, configuración
   efectiva, seed, fechas y resultado. No usar pickle para entradas no confiables.
4. Confirmar manifiesto, resultado, checkpoint y delta del contador en la misma
   transacción. Eliminar incremento previo del motor solo cuando esté integrado
   y probado el reemplazo. Conservar baseline de contadores existentes.
5. Replay offline con lectura de solo lectura y sin importar worker/Gemini;
   verificar hashes y versiones antes de ejecutar. Comparar trades y métricas.

## Después

- Checkpoints de campaña: creación/asociación de misión atómica, resultados
  confirmados una sola vez, reanudación tras muerte de proceso y reinicio.
- Recuperación 429 sin resetear presupuesto; cancelación terminal no se reanuda.
- Integración de caída forzada antes/después de cada commit con subprocesos.
- Versionar bootstrap legacy; no modificar una migración aplicada: añadir versión.
- Verificar CI Windows/Linux en GitHub. Configuración sola no acredita éxito.
- Completar documentación y PR sin fusionar; el diseño de fórmulas ya existe.

## Comandos iniciales

```powershell
cd D:\tradingBot
& D:\Git\cmd\git.exe status --short --branch
& D:\Git\cmd\git.exe log -3 --oneline
.\.venv\Scripts\python.exe -m pytest -q tests/test_versioned_migrations.py
.\.venv\Scripts\python.exe -m pytest -q -ra
```

Git está fuera del PATH. El conector GitHub dio 404, pero la autenticación local
de Git sí accede al repositorio privado tonti1/Quantum-War-Room. Hay un helper
local ignorado audit/persistence_pr_local.py; revisar título, rama, base y cuerpo
antes de usarlo. Actualmente crea borrador y usa un cuerpo parcial obsoleto.
Nunca imprimir ni guardar credenciales. No ejecutar audit/quarantine_test_records.py
ni scripts de mantenimiento sobre state.db. Trabajar exclusivamente con fixtures.

# Persistencia y reproducibilidad: base de implementación

Esta rama es una entrega parcial, no una certificación de los ocho objetivos.

Implementado: migraciones aditivas con versión/checksum, transacción IMMEDIATE,
rechazo de versiones futuras y pruebas de rollback y conservación de tablas
anteriores. Primera migración crea almacenamiento de manifiestos con triggers
de inmutabilidad, checkpoints identificados por operación y ledger de contadores
con deltas no negativos. El bootstrap legacy permanece compatible y todavía
debe incorporarse a un esquema completamente versionado.

Las tablas nuevas aún NO están integradas con el motor: no se afirma que exista
reproducción offline ni checkpoints profesionales completos. No se han ejecutado
migraciones sobre bases reales. Las pruebas usan SQLite temporal.

CI configurada para pull requests en Windows/Linux con Python 3.12 y reportlab
para el fixture PDF. Configuración no equivale a ejecuciones CI verificadas.

Pendiente antes de considerar terminada la misión:
- Manifestar cada ejecución con entrada exacta, SHA256, configuración efectiva,
  AST, parámetros, versiones, semilla, fechas y resultado; almacenar datasets
  inmutables por contenido para evitar duplicarlos.
- Integrar checkpoints atómicos y ledger con el resultado, eliminando ventanas
  entre incremento de contadores, persistencia y confirmación de campaña.
- Reproducción offline que rechace diferencias de código, datos o entorno y
  compare operaciones y métricas, sin SDK Gemini ni credenciales.
- Recuperación tras caída forzada, arranque de Windows, 429 y cancelación, con
  decisiones explícitas sobre operaciones iniciadas pero no confirmadas.
- Pruebas de integración por subproceso y límites de atomicidad DB/archivos.

Diseño posterior de generación de fórmulas: `DISENO_FORMULAS_SEGURAS.md`.

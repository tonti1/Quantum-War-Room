# Reproducción científica de backtests

Los nuevos backtests asociados a una misión archivan en SQLite un manifiesto
inmutable (triggers existentes), el frame exacto utilizado y el resultado completo.
No se convierten ni modifican experimentos históricos. Identidad SHA256 de entrada:
misión, intento, etapa, familias, dataset, hipótesis/fórmulas, parámetros,
configuración efectiva (incluye costos y ejecución sintética), semilla y versiones.
El hash del dataset representa el segmento normalizado analizado, no el CSV fuente.
Se registran las ventanas temporales, fecha UTC, Python, NumPy, Pandas y SHA256 de
cada módulo fuente. La misma operación confirmada retorna su resultado archivado.
Manifiesto, checkpoint, ledger y contadores se confirman en una sola transacción.

## Uso offline

Obtener el experiment_id de experiment_manifests en la base de investigación.
Exportar siempre a una carpeta nueva; no sobrescribir archivos anteriores:

```powershell
python reproduce.py export RUTA_BASE.sqlite EXPERIMENT_ID experiments/EXP_ID
python reproduce.py run experiments/EXP_ID/manifest.json --report experiments/EXP_ID/auditoria.md
```

Export usa SQLite de solo lectura. Run no abre SQLite, no importa worker, no
consulta Gemini y no ejecuta optimización. Usa exclusivamente el dataset y la
configuración del bundle con la versión local exacta del motor. Deben conservarse
los módulos/versiones registrados: el comando rechaza diferencias, no instala
ni ejecuta código descargado del archivo. Copiar el Markdown a Obsidian o indicar
una ruta nueva de salida dentro de su vault; no se exporta silenciosamente a un
vault configurado por credenciales.

Comprobaciones: igualdad exacta de todas las operaciones, PnL, drawdown, profit
factor y hash del resultado completo. Exit code 1 si difiere o hay entradas
inválidas. SHA256 de manifiesto y dataset se verifican antes de ejecutar.
Los experimentos marcados como holdout final no se exportan ni reproducen.

## Límites

- Solo se archivan llamadas nuevas con contexto de misión. Un backtest directo
  sin misión no se archiva automáticamente. No se reconstruyen archivos históricos.
- La identidad agrupa repeticiones de la misma operación: otra réplica científica
  debe tener otra misión/intento/etapa o semilla explícita.
- El archivo guarda el frame por experimento, sin deduplicación de grandes frames.
  Medir tamaño/rendimiento antes de campañas extensas.
- Integridad SHA256 y triggers no son firma digital ni defensa ante un administrador
  que altere simultáneamente archivos y hashes. No hay autenticidad criptográfica.
- El replay requiere versiones exactas. No se promete igualdad entre sistemas
  numéricos distintos; cualquier discrepancia se reporta, no se tolera en silencio.
- Usar el CLI en un proceso dedicado. El contexto heredado aún usa variables de
  entorno de proceso, por lo que no debe ejecutarse concurrentemente en hilos.
- Un crash antes del commit puede repetir cómputo; no duplica resultados archivados
  ni contadores confirmados. Los archivos exportados no se escriben en la misma
  transacción que SQLite; un bundle parcial se rechaza, nunca se usa como válido.
- La protección de holdout usa la etapa registrada por el flujo existente. No
  sustituye una política de permisos frente a llamadas manuales fuera de ese flujo.
- Reproducibilidad no demuestra ventaja estadística, causalidad ni rentabilidad.

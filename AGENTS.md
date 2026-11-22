# Quantum War Room: instrucciones de desarrollo

- Python del proyecto: `.venv/Scripts/python.exe` en Windows. Tests en Linux y
  Windows mediante GitHub Actions. Trabajar en rama independiente; no fusionar
  ni escribir directamente en main sin autorización explícita.
- No operar dinero ni habilitar MT5. No leer/modificar/publicar `.env` ni claves.
  No modificar/publicar SQLite real, históricos, memorias ni reportes previos. Pruebas con fixtures
  aisladas, OHLC sintético y SDK Gemini simulado; nunca consumir cuota real.
- Mantener migraciones existentes inmutables y compatibilidad con checkpoints,
  ledger acumulativo, Strategy Vault, Streamlit y bundles de reproducción.
- Fórmulas solo mediante AST autorizado: sin eval/exec, imports o Python generado.
  Toda operación nueva necesita pruebas de prefijo causal, dominios inválidos y
  ausencia de señales cuando no hay datos suficientes.
- Optimizar únicamente TRAIN. Forward/holdout no alimentan prompts, selección
  de variantes ni memoria TRAIN. El holdout final permanece sellado durante
  descubrimiento; no combinar tres copias parametrizadas como estrategias distintas.
- V4.1: contrato científico antes del primer backtest; registrar criterios,
  hipótesis, origen, datos y fórmula. V4.2 admite `paper_extrapolation` solo con
  IDs de versiones seleccionadas y pasajes revisados en paper_evidence. Distinguir
  metadatos, resumen, texto parcial y texto completo disponible. Un pasaje revisado
  NO equivale a revisar todo el paper; las notas son interpretaciones del revisor.
  No inventar referencias ni declarar replicación. Fuentes sintéticas solo en demos.
- Laboratorios A/B/C: conservar atribución en contratos/resultados y memoria
  TRAIN por laboratorio. Compartir presupuesto de múltiples pruebas por dataset;
  no contar copias parametrizadas como líneas independientes. A/B originales,
  C extrapolación con fuentes revisadas. Demo aislada: demo_scientific_labs.py.
- PF mínimo 1.20 no certifica rentabilidad. V4.1 usa drawdown inicial configurable
  de 4%, sensibilidad, incertidumbre y multiplicidad; nunca rebajar estos controles
  ni modificar asserts para producir aprobación. Mostrar límites de muestra y
  resolución Monte Carlo. Las correcciones estadísticas siguen siendo exploratorias.
- Ejecutar tests focalizados al editar, suite completa antes de publicar y verificar
  CI del SHA enviado. No declarar arreglos sin evidencia. Actualizar documentación
  y CONTINUAR_DESDE_AQUI.md con pruebas reales, límites y próximos comandos.
- La demo científica es `python discovery_v4.py --demo CARPETA_NUEVA --scientific`.
  Archivos de audit/, bundles y datos no deben entrar en commits.
- V4.3: protocolo anidado prerregistrado dentro de TRAIN; no enviar diagnósticos externos a prompts ni elegir folds por PnL. PDF recuperado no equivale a metodología revisada; no publicar PDFs.
- CLI de investigación: research_cli.py usa workspace aislado y no carga .env.
  --allow-real-api es obligatorio para el transporte real; tests siempre simulados.
  No cambiar la política científica para reiniciar presupuestos en el mismo dataset.
  C sin pasajes revisados debe registrar SOURCE_UNAVAILABLE, nunca inventar fuentes.
  Ejecutar pytest con TEMP/TMP y --basetemp nuevos dentro de audit/ si los temporales
  del sistema desaparecen. No incluir borrados locales ajenos ni archivos .rar.
- V5 Fase 1: --scientific-contract usa ScientificProposal versionado; no completar
  ciencia faltante ni cambiar la política de un workspace ya prerregistrado.
  V5 compila a IDs STR- con el ejecutor financiero compartido; to_execution(slot)
  conserva compatibilidad legacy. No mezclar carteras legacy/genéricas sin adaptador.
- V5 ROBUST_EDGE_FIRST: congelar asignación/cola por dataset TRAIN antes de evaluar.
  Los claims son transaccionales e idempotentes; no redistribuir presupuestos según
  OOS. Las prioridades del revisor requieren evidencia explícita, no certifican
  automáticamente la calidad científica. documented no equivale a replicación.
- V5 académico: la revisión generada exige cita exacta del fragmento visible y AST
  válido; se archiva como interpretación NO verificada, nunca réplica ni lectura
  completa. No dar puntuación automática por ganancias publicadas o datos ausentes.
  Las nuevas campañas CLI prerregistran scientific_paper_period_guard; solapamiento
  o período desconocido impiden evidencia forward favorable sin retroalimentar TRAIN.
  Caché/planes corruptos deben detenerse como integridad, no rechazo científico.

- Data Auditor / Statistical Validator: auditar TRAIN crudo antes del normalizador.
  Calendario/timezone/instrumento desconocidos nunca se inventan; volumen opcional
  no bloquea una hipótesis OHLC, pero order flow requiere datos no presentes en M1.
  Estudios mediante science_service: contrato y presupuesto congelados, entradas
  next-open, purging/embargo, bootstrap conjunto de eventos/control por días,
  Bonferroni secuencial y BY descriptivo. VALIDATION nunca retroalimenta TRAIN;
  FINAL_HOLDOUT sellado. No alterar históricos ni políticas de campañas previas.
  Demo: python demo_data_statistical.py --output CARPETA_NUEVA.

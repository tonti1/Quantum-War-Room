# Interpretación y límites de autonomía

El primer lote audit/autonomia-nq-01 no es evidencia válida del DSL B: descubrió
que engine.reversion ignoraba la fórmula. Conservarlo como evidencia del error,
no usarlo para selección. La repetición válida se guarda en otra carpeta y su
identificador final se registra en CONTINUAR_DESDE_AQUI.md.

## Tres clases de evidencia, sin mezclarlas

1. Pruebas sintéticas: SDK sustituido, OHLC sintético, fallos/reinicio y replay.
   El demo científico existente permite C con una fuente sintética explícita;
   esa fuente no se permite en investigación histórica real.
2. NQ M1 real: precios TRAIN originales archivados, cinco fixtures A y cinco B
   escritas localmente. Son hipótesis falsables de prueba, NO hipótesis obtenidas
   de llamadas reales. Cinco turnos C sin fuentes: SOURCE_UNAVAILABLE.
3. Gemini real: cero solicitudes ejecutadas. El smoke necesita autorización y
   cuota/configuración verificadas por el usuario. No se probó calidad científica
   de respuestas reales del modelo ni disponibilidad de la cuenta.

## Pendientes importantes

- C integra pasajes seleccionados mediante paper_evidence y herramientas previas
  de recuperación. No existe en esta entrega un lector autónomo que verifique
  semánticamente metodología, ecuaciones o replicación de papers completos.
- La crítica por prompt es una instrucción al mismo investigador, no una garantía
  de revisión independiente. Python valida AST/tipos/causalidad y presupuestos;
  falta una auditoría general de unidades físicas y falsabilidad del texto.
- La deduplicación de estructura ignora parámetros y normaliza conmutatividad;
  no demuestra equivalencia algebraica universal ni independencia estadística.
  La comparación de PnL/señales independiente permanece necesaria para una terna.
- No se importaron memorias de la base real: deduplicación entre lotes se garantiza
  dentro del workspace. El historial original sigue intacto y no se publica.
- Las fixtures fijas no inventan nuevos mecanismos al agotarse. Gemini autorizado
  sí recibe memoria TRAIN y propone mediante el DSL; no se promete diversidad ni
  ventaja predictiva. Agotar presupuesto científico no autoriza aumentarlo después
  de ver OOS. La resolución Monte Carlo puede ser insuficiente: debe rechazarse.
- CPU y duración se limitan cooperativamente entre variantes. No hay límites duros
  de RAM/CPU por proceso ni suspensión en mitad de un backtest. Un proceso caído
  puede recomputar el trabajo no confirmado, pero no duplicar resultados archivados.
- El watcher de cuota es opcional, acotado y solo reintenta resultados conocidos
  como retryable. No hay recuperación automática de resultados API desconocidos,
  5xx ambiguos, pérdida de energía con el equipo apagado ni tarea Windows instalada.
- El SDK se utiliza mediante un transporte común secuencial; las conexiones del
  cliente se abren por solicitud. No se ha añadido un pool persistente de clientes.
- La cuota compartida CLI no contabiliza otras aplicaciones, la interfaz antigua
  ejecutada por separado sin QWR_QUOTA_DB, otros equipos o llamadas fuera del
  regulador. Configurar el mismo ledger al ejecutar conjuntamente esos procesos.
- No se ha certificado rollover del continuo, calendario/DST de sesiones ni fills
  M1, spreads históricos o reglas actuales de una cuenta de fondeo. Los costos son
  supuestos explícitos. Los gaps pueden sobrepasar barreras de riesgo sin que el
  simulador oculte la pérdida. Ver AUDITORIA_SIMULADOR_NQ.md.
- El forward que pueda ejecutarse está dentro del antiguo TRAIN; no constituye
  evidencia genuinamente nueva frente a investigación histórica previa. Ningún
  resultado forward se envía a prompts ni a memoria para adaptar hipótesis.

La primera estrategia robusta requiere superar TRAIN, incertidumbre, sensibilidad,
costos y evaluación cronológica con parámetros congelados, además de auditoría de
datos/fills e independencia fuera de muestra. Una prueba de integración exitosa
no satisface por sí misma esos requisitos. No existe una promesa de rentabilidad.

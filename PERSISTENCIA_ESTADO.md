# Checkpoints persistentes: alcance verificado

Implementados checkpoints transaccionales de creación/asociación y confirmación de ciclos,
cache persistente de propuestas Gemini y trials idempotentes. Véase CONTINUAR_DESDE_AQUI.md
para pruebas, recuperación y límites. Las migraciones existentes se conservaron sin editar.

No se implementaron manifiestos ni reproducción offline. Las tablas preliminares de
manifiestos/ledger de la etapa anterior todavía no constituyen esas capacidades.
La reanudación es explícita: no se instaló una tarea de arranque de Windows.
Las solicitudes externas cuyo resultado se desconoce se bloquean en recuperación,
en lugar de afirmar una garantía exactly-once que el proveedor no ofrece.

# Continuar Quantum War Room V4.1

Fecha: 2026-11-02. Rama: codex/v41-investigador-cuantitativo.
PR #5 borrador: https://github.com/tonti1/Quantum-War-Room/pull/5
Base: codex/integracion-descubridor-v4 (PR #4); dependencia transitiva PR #3.
Los PR #3 y #4 seguían sin fusionar, con CI Windows/Linux aprobado al iniciar.
No se fusionó ninguno. No escribir en main ni cambiar datos/credenciales reales.

## Incremento implementado
Commit funcional df0cd47: operadores econométricos causales; contrato de hipótesis
original antes de TRAIN, criterios y parrilla prerregistrados, trazabilidad dentro
de manifiestos offline; sensibilidad de parámetros; incertidumbre por bootstrap
circular de bloques y corrección de multiplicidad planificada, con rechazo por
muestra/resolución insuficiente. UI y supervisor con presupuesto científico global.
Drawdown V4.1 inicial configurable 4%, PF >=1.20. Holdout final sellado.
AGENTS.md actualizado; especificación y límites: V41_INVESTIGADOR.md.

## Pruebas realmente realizadas
181 passed, 1 skipped (reportlab ausente), 208.38 s.
Log local ignorado: audit/v41-release.txt. Focalizadas: 27 aprobadas.
Demo audit/v41-release-demo: 2 hipótesis, COMPLETADO, cero llamadas API,
ambas rechazadas TRAIN. Replay audit/v41-replay.json: operaciones, PnL,
drawdown, PF y resultado completo idénticos.
Conservación SHA-256: 368 archivos originales sin cambios (state.db/data/reports).
Índice revisado: 123 archivos sin incidencias. Sin campaña real ni trading.
CI Windows/Linux del PR #5: consultar el último SHA y su evidencia en Actions
antes de aprobar; el CI de los padres no sustituye el CI de esta rama.

## Pendiente (no declarar misión completa)
1. Fuentes académicas: ingestión y revisión verificable de textos completos.
   Actualmente solo se aceptan hipótesis originales sin citas; papers se rechazan.
2. Control de búsqueda adaptativa, sensibilidad a tamaño de bloque, potencia y
   exposición externa. El bootstrap actual es exploratorio bajo supuestos.
3. Selección de tres lógicas independientes, dependencia de cartera y validación
   definitiva. No confundir tres parámetros similares ni tres PF altos con ello.
4. CPU acumulativa entre reinicios y límites duros por proceso. El límite CPU
   actual es cooperativo por invocación (120s por defecto), no un sandbox.
5. Ampliar optimización matemática: actualmente umbral/riesgo sobre AST propuesto,
   sin aprender nuevos operadores ni implementar toda la econometría posible.

```powershell
cd D:\tradingBot
git status --short --branch
git log -4 --oneline
.\.venv\Scripts\python.exe -m pytest -q -ra
.\.venv\Scripts\python.exe discovery_v4.py --demo audit/demo-v41-nueva --scientific
```
La carpeta demo debe ser nueva. No publicar audit/, SQLite ni bundles privados.
No ejecutar scripts de limpieza ni ampliar protocolos tras observar OOS para
conseguir aprobación. No fusionar PR sin autorización explícita.

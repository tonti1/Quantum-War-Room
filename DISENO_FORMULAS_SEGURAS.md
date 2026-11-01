# Diseño propuesto: fórmulas generadas por agentes

Estado: diseño, no implementado. Depende de completar la reproducción offline
y los manifiestos inmutables integrados en el motor.

Los agentes propondrán un AST JSON de una DSL versionada. No se admitirá Python,
eval, imports, llamadas a funciones arbitrarias, acceso a archivos ni red.
El catálogo contendrá operadores numéricos, ventanas causales, desplazamientos
no negativos y constantes finitas acotadas. Se limitarán profundidad, número
de nodos, longitud de ventana, tiempo, memoria y tamaño de salida.

Antes de ejecutar: validar esquema, unidades, dominio, divisiones por cero,
valores no finitos y causalidad. La auditoría debe modificar únicamente datos
futuros y demostrar que ninguna señal pasada cambia. Toda propuesta conserva
AST original, AST normalizado, hash, versión DSL, contexto permitido y veredicto.

Ejecutar en proceso desechable con identidad restringida, sin secretos ni red,
entrada de solo lectura y límites de CPU/memoria. Un proceso Python ordinario no
es una frontera de seguridad: Linux requiere contenedor/aislamiento del kernel;
Windows requiere una frontera equivalente y límites de Job Objects. No ejecutar
propuestas no confiables hasta verificar esa frontera en ambos sistemas.

La evaluación usa solo TRAIN. Holdout y resultados finales quedan fuera del
contexto del agente. Registrar todos los intentos, incluyendo descartes, para
controlar selección múltiple. La admisión de una fórmula no certifica ventaja.

Criterios de aceptación: corpus adversarial sin escapes, cancelación de fórmulas
costosas, determinismo entre ejecuciones, detección de señales anticipatorias,
reproducción offline del AST y conservación de resultados ante caída del proceso.

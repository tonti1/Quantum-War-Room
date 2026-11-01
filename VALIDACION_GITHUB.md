# Publicación de la auditoría de estabilidad

Fecha de verificación: 1 de noviembre de 2026, America/Cancun.

## Alcance de la rama

Al preparar esta publicación, `main` local y remoto apuntaban a
`99b5aea35ce11cb172feec97ccf3505eae7d014d`. Ese commit inicial ya contiene las
correcciones de la auditoría y sus pruebas. No hay un conjunto de cambios
funcionales sin commit que deba atribuirse de nuevo a esta rama.

`fix/auditoria-estabilidad` prepara su publicación: exclusiones adicionales de
archivos privados, retirada del seguimiento de diagnósticos locales y scripts
de mantenimiento específicos de la máquina, evidencia de verificación y tareas
posteriores. Retirar del seguimiento conserva los archivos locales y no borra
su presencia en commits anteriores. No se reescribe el historial.

La implementación auditada incluye exclusividad por proceso, recuperación de
ciclos, cierre de conexiones SQLite, protección y conteo de Gemini, conservación
del holdout entre investigaciones y distinción entre replay TRAIN y OOS.
Consultar `AUDITORIA_2026-11-01.md` para sus límites y la auditoría original.

## Pruebas y aislamiento

Comando ejecutado nuevamente con el entorno Python 3.12 existente:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -ra
```

Resultado: **108 aprobadas, 1 omitida**. La omitida requiere `reportlab` para
generar el PDF de prueba. Permanecen avisos de deprecación Pandas/NumPy; no se
ocultaron ni se actualizaron dependencias durante esta publicación.

La suite usa bases temporales, reportes y Obsidian aislados y Gemini simulado.
Incluye las cinco páginas de Streamlit, exclusión de un segundo proceso,
recuperación de ciclo tras fallo, contadores, sellado de holdout y un ciclo
sintético del supervisor. No utiliza una base de producción ni hace operaciones
financieras. El registro bruto permanece local en `audit/github-verification.txt`.

`audit/environment-lock.txt` registra las versiones instaladas. El comprobador
`audit/smoke_processes.py` permite repetir la prueba de procesos en una copia
aislada; la evidencia original de procesos figura en la auditoría anterior.

## Exclusiones de publicación

No se incluyen `.env`, credenciales, secretos Streamlit, históricos privados,
bases SQLite y sus archivos auxiliares, reportes, logs ni respaldos. Los
`.env.example` contienen exclusivamente valores de ejemplo. Los diagnósticos
locales bajo `audit/` quedan excluidos, salvo el registro de dependencias y el
comprobador aislado. Se revisan rutas y firmas de credenciales en el índice antes
del commit; esa revisión no constituye una garantía universal de detección de
todos los formatos posibles de secretos.

## Siguientes tareas, en orden

1. **Persistencia y recuperación.** Esquema versionado, transacciones de checkpoint
   y pruebas de caída forzada en cada transición. Criterio: reiniciar tras matar
   el proceso conserva el experimento, no duplica ciclos ni abre otra vez holdouts.
   Usar copias sintéticas de SQLite, nunca la base real para inyectar fallos.
2. **Manifiesto inmutable de experimento.** Registrar commit, dependencias,
   configuración efectiva, semilla, identidad del mercado/dataset y respuesta
   Gemini original. Criterio: reproducir offline un experimento sin consultar al
   modelo y comparar operaciones y métricas con tolerancias explícitas.
3. **Protocolo científico previo a la búsqueda.** Fijar ventanas, hipótesis,
   criterios de rechazo, presupuesto de selección y evaluación futura; añadir
   estimación de incertidumbre y control de múltiples comparaciones. Criterio:
   ninguna métrica de holdout llega al generador ni se etiqueta replay como OOS.
4. **Validación de ejecución.** Contrastar el proxy OHLC con fixtures de ticks,
   gaps, spread y stops; identificar falsos positivos de brecha intrabar.
   Criterio: discrepancias conocidas medibles y documentadas, sin trading real.
5. **CI y servicios separados.** Matriz Windows/Linux, dependencia PDF de pruebas,
   comprobación de secretos y separación de UI/persistencia/investigación.
   Añadir pruebas de contrato de Gemini y una comprobación real opcional con
   presupuesto explícito, sin hacerla requisito para reproducir experimentos.

Pendientes: disponibilidad y cuotas reales de Gemini, límites de parada
cooperativa, trazas incompletas de holdouts legacy y validez estadística externa.
La auditoría no certifica rentabilidad ni cumplimiento completo de reglas de
fondeo. El pull request debe revisarse antes de fusionarlo.

# Preservación de los siete intentos descartados

Se conservaron las siete carpetas completas en un respaldo privado y se cotejó el SHA-256 de cada archivo con su original. El respaldo y su inventario quedan fuera del ZIP. Esta copia para compartir contiene los manifiestos y trazas saneadas, los registros y artefactos disponibles de Core-V1, y los extractos del registro del operador que acreditan las detenciones. Se mantuvo la numeración de líneas de los JSONL y se dejaron intactas en la copia las anomalías de serialización que causaron descartes. Cada archivo tiene su procedencia y hash en el proveniencia.json de su intento.

## Motivo y decisión

| Intento | Hecho registrado | Quién detuvo o descartó |
|---|---|---|
| T1-1-bmad-20261221-211246 | Conflicto entre uv 0.9.8 y 0.14.0 antes de implementar. App Server, línea 199. | BMAD detuvo su flujo. El operador externo ordenó el cierre del intento y lo trató como incidencia técnica. |
| T1-3-core-20261221-212228 | El agente declaró la implementación hecha en App Server, línea 483. El controlador registró que no había Gate pendiente. Sesión del operador, línea 3183. | El controlador detuvo la secuencia. El operador externo excluyó el intento en la línea 3198. |
| T2-1-core-20261222-104814 | El agente declaró la implementación completa en App Server, línea 1248. El controlador registró que no había Gate pendiente. Sesión del operador, línea 4354. | El controlador detuvo la secuencia. El operador externo excluyó el intento en la línea 4366. |
| T2-4-core-20261222-105009 | JSON inválido en framework-events.jsonl, línea 4. | El controlador abortó al leer el registro. El operador externo confirmó que no aprobó S01 en la línea 5273. |
| T3-2-core-20261224-132433 | JSON inválido en framework-events.jsonl, línea 10, antes de aprobar S02. | El controlador abortó al leer el registro. El operador externo confirmó el descarte en la línea 6473. |
| T3-2-core-20261224-150641 | S01 en framework-events.jsonl, línea 10, pedía aprobar una Specification ausente de artifacts.jsonl. La línea 1 del registro contiene solo Codebase. | El controlador rechazó la referencia. La sesión del operador conserva el error en la línea 6532 y el descarte en la 6632. |
| T3-2-core-20261224-151045 | Separador literal en framework-events.jsonl, línea 4, antes de aprobar S01. | El controlador abortó al leer el registro. El operador externo confirmó el descarte en la línea 6632. |

Cada archivo motivo-y-decision.json contiene la ruta original, el número de línea y la cita literal que respalda la fila correspondiente. Cuando un intento no produjo un artefacto o registro solicitado, proveniencia.json indica «No disponible».

## Reconstrucción y análisis posterior

Ambos agentes declararon terminada su implementación antes del descarte. En copias nuevas se reprodujeron las ediciones en orden sobre el commit y árbol exactos de cada intento. Se comprobaron los diffs y listados capturados por terminal, y los archivos finales se cotejaron byte por byte con los contenedores originales detenidos. En pandas se fijó LF en el checkout de reconstrucción para igualar los bytes de Linux. Los comandos de terminal registrados fueron cotejados como inspecciones, pruebas o comprobaciones de estado. Las ediciones de producto recuperadas aparecen en fileChange.

- **MLflow.** Una edición sobre mlflow/entities/webhook.py, App Server línea 254. El diff acumulado de la línea 346 coincide con el reconstruido.
- **pandas.** Trece ediciones sobre common.py, groupby.py y sample.py. El diff intermedio de la línea 809 coincide; las listas de archivos de las líneas 831 y 1138 también. La secuencia íntegra y los hashes antes y después están en verificacion.json.

Las dos evaluaciones posteriores usaron FeatureBench 0.3.0, la revisión congelada del dataset y la imagen oficial de cada tarea. Los resultados siguientes corresponden exclusivamente a los intentos descartados. Las 12 corridas válidas y ejecuciones.csv se conservaron intactas.

| Intento | F2P | P2P | Resuelto |
|---|---:|---:|---|
| T1-3-core-20261221-212228 | 0/12 | 195/195 | No |
| T2-1-core-20261222-104814 | 13/14 | 95/95 | No |

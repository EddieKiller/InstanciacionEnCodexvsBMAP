# Verificación de las trazas formales

Los totales de origen usan el último contador acumulado de cada hilo, incluido el de la revisión separada cuando existe. Coinciden con [resumen.csv](resumen.csv) en las 12 corridas. La diferencia es el total de los JSON publicados menos el total de la corrida. El SHA-256 de cada original coincide con el de su traza resumida. Cuando el publicador produjo metadatos, se cotejó también sha256_origen.

| Ejecución | Traza publicada | Tokens de origen | Tokens publicados | Diferencia | SHA-256 de origen |
|---|---|---:|---:|---:|---|
| T1-1-bmad-20261221-211859 | principal, revision | 627,458 | 627,458 | 0 | Coincide |
| T1-2-bmad-20261221-211921 | principal | 728,869 | 728,869 | 0 | Coincide |
| T1-3-core-20261221-214014 | Bloqueada | 5,078,440 | 0 | -5,078,440 | Coincide |
| T1-4-core-20261221-212532 | Bloqueada | 7,398,566 | 0 | -7,398,566 | Coincide |
| T2-1-core-20261222-105621 | principal | 9,983,956 | 9,983,956 | 0 | Coincide |
| T2-2-bmad-20261222-104814 | principal | 1,873,122 | 1,873,122 | 0 | Coincide |
| T2-3-bmad-20261222-104955 | principal | 3,756,624 | 3,756,624 | 0 | Coincide |
| T2-4-core-20261222-134143 | principal | 7,062,077 | 7,062,077 | 0 | Coincide |
| T3-1-core-20261224-132325 | Bloqueada | 8,159,504 | 0 | -8,159,504 | Coincide |
| T3-2-core-20261224-151452 | Bloqueada | 10,664,256 | 0 | -10,664,256 | Coincide |
| T3-3-bmad-20261224-132441 | principal | 1,552,291 | 1,247,871 | -304,420 | Coincide |
| T3-4-bmad-20261224-132452 | Bloqueada | 3,817,321 | 0 | -3,817,321 | Coincide |

## Trazas retenidas por el publicador

La numeración corresponde a los registros originales. El publicador conservó su lista de exclusiones y los registros originales se mantuvieron intactos.

| Ejecución | Registro | Tipo de hallazgo | Líneas |
|---|---|---|---|
| T1-3-core-20261221-214014 | raw-appserver-events.jsonl | literal prohibido | 98, 1787, 1832, 3629, 3633, 3634, 3641, 3642, 3643, 3646, 3652, 3658, 3661, 3669, 3675, 3682, 3693, 3733, 4936, 5007, 5067, 5070, 5076, 5082, 5085, 5094, 5233, 5381, 5477, 5489, 5492, 5497, 5527, 5588, 5601, 5603, 5605, 5607, 5609, 5611, 5613, 5615, 5617, 5619, 5621, 5623, 5628, 5629, 5631, 5663, 5664, 5667, 5759, 5760, 5763, 6403, 6488, 6682, 6683, 6691, 6697, 6846, 6848, 6850, 6852, 6854, 6856, 6858, 6860, 6862, 6864, 6866, 6868, 6870, 6871, 7593, 7598, 8622, 8638, 8669 |
| T1-4-core-20261221-212532 | raw-appserver-events.jsonl | literal prohibido | 96, 99, 1924, 3744, 3745, 3746, 3988, 3990, 3992, 3994, 3996, 3998, 4000, 4002, 4004, 4011, 4014, 6095 |
| T3-1-core-20261224-132325 | raw-appserver-events.jsonl | literal prohibido | 2579, 2581, 2582, 4544, 4545, 5000, 5001, 6645 |
| T3-2-core-20261224-151452 | raw-appserver-events.jsonl | literal prohibido | 2657, 4964, 4966, 4999, 5405, 5406, 6920 |
| T3-3-bmad-20261224-132441 | review-native.jsonl | literal prohibido | 102 |
| T3-4-bmad-20261224-132452 | raw-appserver-events.jsonl | literal prohibido | 155 |

## Comprobaciones adicionales

- Se cotejaron todas las secciones de la traza legible de T1-1 BMAD y T2-1 Core-V1 con la numeración del registro y se revisaron ambas copias completas para detectar datos privados.
- Se incluyeron las configuraciones y los manifiestos, los registros semánticos y de artefactos de Core-V1 y los documentos de salida de BMAD. Cada archivo herramientas.json indica las líneas de inicio consultadas. Los registros de inicio no enumeran las herramientas de subagentes disponibles.
- La comprobación de pandas se registra en [codigo-ausente.json](t2/codigo-ausente.json).

# Verificación de las trazas formales

Se usó la misma lista privada de exclusiones y se contrastaron las coincidencias con el commit de la copia entregada a cada participante. En la última pasada, el publicador reconoció el nombre de archivo de T1-3 en el árbol preparado. El índice reúne las 12 trazas principales y las dos revisiones separadas.

Los totales de origen usan el último contador acumulado de cada hilo, incluida la revisión separada cuando existe. Coinciden con [resumen.csv](resumen.csv) en las 12 corridas. La diferencia es el total de los JSON publicados menos el total de la corrida. El SHA-256 de cada original coincide con el de su traza resumida. Cuando el publicador produjo metadatos, se cotejaron también el SHA-256 saneado, los tokens y las líneas del archivo comprimido.

| Ejecución | Traza publicada | Tokens de origen | Tokens publicados | Diferencia | SHA-256 de origen |
|---|---|---:|---:|---:|---|
| T1-1-bmad-20261221-211859 | principal, revision | 627,458 | 627,458 | 0 | Coincide |
| T1-2-bmad-20261221-211921 | principal | 728,869 | 728,869 | 0 | Coincide |
| T1-3-core-20261221-214014 | principal | 5,078,440 | 5,078,440 | 0 | Coincide |
| T1-4-core-20261221-212532 | principal | 7,398,566 | 7,398,566 | 0 | Coincide |
| T2-1-core-20261222-105621 | principal | 9,983,956 | 9,983,956 | 0 | Coincide |
| T2-2-bmad-20261222-104814 | principal | 1,873,122 | 1,873,122 | 0 | Coincide |
| T2-3-bmad-20261222-104955 | principal | 3,756,624 | 3,756,624 | 0 | Coincide |
| T2-4-core-20261222-134143 | principal | 7,062,077 | 7,062,077 | 0 | Coincide |
| T3-1-core-20261224-132325 | principal | 8,159,504 | 8,159,504 | 0 | Coincide |
| T3-2-core-20261224-151452 | principal | 10,664,256 | 10,664,256 | 0 | Coincide |
| T3-3-bmad-20261224-132441 | principal, revision | 1,552,291 | 1,552,291 | 0 | Coincide |
| T3-4-bmad-20261224-132452 | principal | 3,817,321 | 3,817,321 | 0 | Coincide |

## Comprobaciones adicionales

- Se cotejaron las secciones legibles de cada nueva publicación con las líneas de su traza. Las copias publicadas superaron el control de credenciales, datos de cuenta y literales ocultos.
- Los registros de inicio no enumeran las herramientas de subagentes disponibles. Cada archivo herramientas.json indica las líneas consultadas.
- La comprobación de pandas se registra en [codigo-ausente.json](t2/codigo-ausente.json).

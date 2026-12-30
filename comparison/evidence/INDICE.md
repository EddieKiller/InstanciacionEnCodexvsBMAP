# Índice de la evidencia del primer experimento

Este archivo se genera con `python comparison/resumir_evidencia.py`. Los resultados oficiales están en
[ejecuciones.csv](../ejecuciones.csv) y no cambian con este índice.

## Ejecuciones válidas

F2P son las pruebas de la funcionalidad pedida y P2P las de lo que ya funcionaba. Los tokens suman entrada y salida
de todos los hilos del tratamiento, incluida la entrada leída desde caché. Los minutos descuentan los silencios de más
de cinco minutos entre eventos de la traza resumida.

| Fila | Sistema | Qué recibió | Tokens | Minutos | F2P | P2P | Resultado | Traza | Traza completa |
|---|---|---|---:|---:|---:|---:|---|---|---|
| t1.1 | BMAD | [enunciado](formal/t1/enunciado.md) · [primer turno](T1-1-bmad-20261221-211859/entrada.json) | 0,63 M | 3,8 | 0/12 | 195/195 | [cambio](T1-1-bmad-20261221-211859/product.patch) | [resumida](T1-1-bmad-20261221-211859/traza-resumida.json) | [legible](T1-1-bmad-20261221-211859/traza/principal.md) · [completa](T1-1-bmad-20261221-211859/traza/principal.jsonl.gz) · revisión separada: [legible](T1-1-bmad-20261221-211859/traza/revision.md) |
| t1.2 | BMAD | [enunciado](formal/t1/enunciado.md) · [primer turno](T1-2-bmad-20261221-211921/entrada.json) | 0,73 M | 3,3 | 0/12 | 195/195 | [cambio](T1-2-bmad-20261221-211921/product.patch) | [resumida](T1-2-bmad-20261221-211921/traza-resumida.json) | [legible](T1-2-bmad-20261221-211921/traza/principal.md) · [completa](T1-2-bmad-20261221-211921/traza/principal.jsonl.gz) |
| t1.3 | Core-V1 | [enunciado](formal/t1/enunciado.md) · [primer turno](T1-3-core-20261221-214014/entrada.json) · [instrucciones](formal/instrucciones-core/T1-3-core-20261221-214014.md) | 5,08 M | 20,5 | 0/12 | 195/195 | [cambio](T1-3-core-20261221-214014/product.patch) | [resumida](T1-3-core-20261221-214014/traza-resumida.json) | [legible](T1-3-core-20261221-214014/traza/principal.md) · [completa](T1-3-core-20261221-214014/traza/principal.jsonl.gz) |
| t1.4 | Core-V1 | [enunciado](formal/t1/enunciado.md) · [primer turno](T1-4-core-20261221-212532/entrada.json) · [instrucciones](formal/instrucciones-core/T1-4-core-20261221-212532.md) | 7,40 M | 14,6 | 0/12 | 195/195 | [cambio](T1-4-core-20261221-212532/product.patch) | [resumida](T1-4-core-20261221-212532/traza-resumida.json) | [legible](T1-4-core-20261221-212532/traza/principal.md) · [completa](T1-4-core-20261221-212532/traza/principal.jsonl.gz) |
| t2.1 | Core-V1 | [enunciado](formal/t2/enunciado.md) · [primer turno](T2-1-core-20261222-105621/entrada.json) · [instrucciones](formal/instrucciones-core/T2-1-core-20261222-105621.md) | 9,98 M | 24,3 | 12/14 | 95/95 | [cambio](T2-1-core-20261222-105621/product.patch) | [resumida](T2-1-core-20261222-105621/traza-resumida.json) | [legible](T2-1-core-20261222-105621/traza/principal.md) · [completa](T2-1-core-20261222-105621/traza/principal.jsonl.gz) |
| t2.2 | BMAD | [enunciado](formal/t2/enunciado.md) · [primer turno](T2-2-bmad-20261222-104814/entrada.json) | 1,87 M | 6,1 | 9/14 | 95/95 | [cambio](T2-2-bmad-20261222-104814/product.patch) | [resumida](T2-2-bmad-20261222-104814/traza-resumida.json) | [legible](T2-2-bmad-20261222-104814/traza/principal.md) · [completa](T2-2-bmad-20261222-104814/traza/principal.jsonl.gz) |
| t2.3 | BMAD | [enunciado](formal/t2/enunciado.md) · [primer turno](T2-3-bmad-20261222-104955/entrada.json) | 3,76 M | 9,7 | 13/14 | 95/95 | [cambio](T2-3-bmad-20261222-104955/product.patch) | [resumida](T2-3-bmad-20261222-104955/traza-resumida.json) | [legible](T2-3-bmad-20261222-104955/traza/principal.md) · [completa](T2-3-bmad-20261222-104955/traza/principal.jsonl.gz) |
| t2.4 | Core-V1 | [enunciado](formal/t2/enunciado.md) · [primer turno](T2-4-core-20261222-134143/entrada.json) · [instrucciones](formal/instrucciones-core/T2-4-core-20261222-134143.md) | 7,06 M | 25,2 | 12/14 | 95/95 | [cambio](T2-4-core-20261222-134143/product.patch) | [resumida](T2-4-core-20261222-134143/traza-resumida.json) | [legible](T2-4-core-20261222-134143/traza/principal.md) · [completa](T2-4-core-20261222-134143/traza/principal.jsonl.gz) |
| t3.1 | Core-V1 | [enunciado](formal/t3/enunciado.md) · [primer turno](T3-1-core-20261224-132325/entrada.json) · [instrucciones](formal/instrucciones-core/T3-1-core-20261224-132325.md) | 8,16 M | 22,7 | 11/17 | 98/98 | [cambio](T3-1-core-20261224-132325/product.patch) | [resumida](T3-1-core-20261224-132325/traza-resumida.json) | [legible](T3-1-core-20261224-132325/traza/principal.md) · [completa](T3-1-core-20261224-132325/traza/principal.jsonl.gz) |
| t3.2 | Core-V1 | [enunciado](formal/t3/enunciado.md) · [primer turno](T3-2-core-20261224-151452/entrada.json) · [instrucciones](formal/instrucciones-core/T3-2-core-20261224-151452.md) | 10,66 M | 19,4 | 11/17 | 98/98 | [cambio](T3-2-core-20261224-151452/product.patch) | [resumida](T3-2-core-20261224-151452/traza-resumida.json) | [legible](T3-2-core-20261224-151452/traza/principal.md) · [completa](T3-2-core-20261224-151452/traza/principal.jsonl.gz) |
| t3.3 | BMAD | [enunciado](formal/t3/enunciado.md) · [primer turno](T3-3-bmad-20261224-132441/entrada.json) | 1,55 M | 8,2 | 11/17 | 98/98 | [cambio](T3-3-bmad-20261224-132441/product.patch) | [resumida](T3-3-bmad-20261224-132441/traza-resumida.json) | [legible](T3-3-bmad-20261224-132441/traza/principal.md) · [completa](T3-3-bmad-20261224-132441/traza/principal.jsonl.gz) · revisión separada: [legible](T3-3-bmad-20261224-132441/traza/revision.md) |
| t3.4 | BMAD | [enunciado](formal/t3/enunciado.md) · [primer turno](T3-4-bmad-20261224-132452/entrada.json) | 3,82 M | 10,1 | 11/17 | 98/98 | [cambio](T3-4-bmad-20261224-132452/product.patch) | [resumida](T3-4-bmad-20261224-132452/traza-resumida.json) | [legible](T3-4-bmad-20261224-132452/traza/principal.md) · [completa](T3-4-bmad-20261224-132452/traza/principal.jsonl.gz) |

Trazas completas publicadas: 12 de 12. Donde dice «falta», el original sigue en el equipo donde se ejecutó. El [encargo para el agente local](../COMPLETAR_EVIDENCIA.md)
indica cómo publicarlo.

Todas las cifras, con la caché por separado, están en [resumen.csv](formal/resumen.csv). El consumo de cada agente está en
[por-hilo.csv](formal/tokens/por-hilo.csv).

## Intentos descartados

Estos intentos no forman parte de los resultados. Se publican para que se vea cuántas veces hubo que repetir y por qué.

| Intento | Tokens | F2P | Motivo | Traza |
|---|---:|---|---|---|
| T1-1-bmad-20261221-211246 | 0,05 M | sin evaluar | [motivo](descartados/T1-1-bmad-20261221-211246/motivo-y-decision.json) | [legible](descartados/T1-1-bmad-20261221-211246/traza/principal.md) · [completa](descartados/T1-1-bmad-20261221-211246/traza/principal.jsonl.gz) |
| T1-3-core-20261221-212228 | 0,20 M | 0/12, evaluado después | [motivo](descartados/T1-3-core-20261221-212228/motivo-y-decision.json) | [legible](descartados/T1-3-core-20261221-212228/traza/principal.md) · [completa](descartados/T1-3-core-20261221-212228/traza/principal.jsonl.gz) |
| T2-1-core-20261222-104814 | 1,96 M | 13/14, evaluado después | [motivo](descartados/T2-1-core-20261222-104814/motivo-y-decision.json) | [legible](descartados/T2-1-core-20261222-104814/traza/principal.md) · [completa](descartados/T2-1-core-20261222-104814/traza/principal.jsonl.gz) |
| T2-4-core-20261222-105009 | 0,79 M | sin evaluar | [motivo](descartados/T2-4-core-20261222-105009/motivo-y-decision.json) | [legible](descartados/T2-4-core-20261222-105009/traza/principal.md) · [completa](descartados/T2-4-core-20261222-105009/traza/principal.jsonl.gz) |
| T3-2-core-20261224-132433 | 1,89 M | sin evaluar | [motivo](descartados/T3-2-core-20261224-132433/motivo-y-decision.json) | [legible](descartados/T3-2-core-20261224-132433/traza/principal.md) · [completa](descartados/T3-2-core-20261224-132433/traza/principal.jsonl.gz) |
| T3-2-core-20261224-150641 | 0,96 M | sin evaluar | [motivo](descartados/T3-2-core-20261224-150641/motivo-y-decision.json) | [legible](descartados/T3-2-core-20261224-150641/traza/principal.md) · [completa](descartados/T3-2-core-20261224-150641/traza/principal.jsonl.gz) |
| T3-2-core-20261224-151045 | 0,82 M | sin evaluar | [motivo](descartados/T3-2-core-20261224-151045/motivo-y-decision.json) | [legible](descartados/T3-2-core-20261224-151045/traza/principal.md) · [completa](descartados/T3-2-core-20261224-151045/traza/principal.jsonl.gz) |

## Operador

- [Instrucciones que recibió el operador](formal/operador/instrucciones.md) y [documento de T1](../OPERAR_T1.md)
- [Las 27 respuestas del operador a los tratamientos](formal/operador/respuestas.csv)
- [Tokens del operador por tarea](formal/tokens/operador.csv). No se pueden asignar a una ejecución.

## Otros datos

- [Clasificación de las fallas F2P](formal/fallas-f2p-clasificadas.csv), sin nombres de pruebas
- [Pausas de Core-V1](formal/pausas-core.csv)
- [Cómo se conservaron los intentos descartados](descartados/informe-preservacion.md)

## Qué no se publica

No se publican credenciales, datos de la cuenta, la solución de referencia, los nombres de las pruebas ocultas ni los
informes del evaluador que los contienen. En las trazas se reemplazaron el nombre de usuario y el del equipo. Los eventos
de la cuenta conservan su línea, pero no su contenido.

# Segundo experimento

Compara Core-V1, BMAD completo y BMAD solo con `build` en 8 tareas de FeatureBench, con 48 ejecuciones.
El [diseño](DISENO.md) explica las hipótesis, los tratamientos y el análisis. La [guía de evidencia](EVIDENCIA.md)
fija las carpetas y la forma de subir las trazas.

El primer experimento está en [`comparison`](../comparison) y no se modifica.

Cada encargo lo hace un agente distinto, en un chat o una sesión nueva:

| Orden | Encargo | Quién lo hace | Termina cuando |
|---|---|---|---|
| 1 | [PREPARAR.md](PREPARAR.md) | Preparador, en un chat nuevo de Codex | El piloto queda listo para correr |
| 2 | [OPERAR.md](OPERAR.md), para el piloto | `gpt-6.2-sol` con razonamiento medio. Lo abre `iniciar_operador.py` | Hay una corrida de cada tratamiento |
| 3 | Revisar y congelar, en el chat del preparador | Preparador e investigador | Existe la etiqueta `muestra-formal-v2` |
| 4 | [REVISAR_TAREAS.md](REVISAR_TAREAS.md) | Revisor, en otro chat nuevo de Codex | Están elegidas las 8 tareas |
| 5 | [OPERAR.md](OPERAR.md), para las 48 ejecuciones | `gpt-6.2-sol` con razonamiento medio, una sesión nueva por intento | Las 48 están cerradas y evaluadas |

El programa `iniciar_operador.py` todavía no existe. Lo construye el preparador.

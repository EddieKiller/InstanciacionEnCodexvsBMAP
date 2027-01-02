# Segundo experimento: Core-V1 y BMAD con agentes separados

Se comparan tres formas de trabajo en 8 tareas nuevas, con 48 ejecuciones: Core-V1, BMAD completo y BMAD solo con `build`. Se miden las pruebas nuevas y previas aprobadas, los tokens y la duración. Las ejecuciones las correrá GPT 6.2 Sol en modo medio, que responderá las Gates con textos fijados de antemano. No será el mismo agente que prepare el ambiente.

## Decisiones del diseño

Los valores confirmados ya no cambian. Los propuestos se fijan antes de congelar la muestra.

| Decisión | Valor | Estado |
| --- | --- | --- |
| Cantidad de tareas | 8 tareas, 2 repeticiones por tratamiento | Confirmado. Con tres tratamientos son 48 ejecuciones |
| Tratamientos | Core-V1, BMAD completo y BMAD solo con `build` | Confirmado |
| Hipótesis de P2P | Se mantiene, como efecto colateral | Confirmado |
| Agente que corre las tareas | GPT 6.2 Sol con razonamiento medio, distinto del que prepara el ambiente | Confirmado |
| Si un sistema se salta sus agentes | Se guarda y evalúa ese intento, y se repite hasta obtener uno completo, con un máximo de 3 intentos | Propuesto |
| Análisis cualitativo de trazas | Después del experimento, sobre 12 ejecuciones y los intentos que se saltaron agentes | Propuesto |
| Agente de análisis de BMAD | Se incluye en BMAD completo | Propuesto. BMAD lo considera opcional |
| Tiempo máximo por ejecución | 120 minutos activos | Propuesto. Se confirma con el piloto, antes de sortear las tareas |

## Tipo de estudio

El estudio principal es un experimento cuantitativo. La pregunta es si existe una diferencia, y eso se responde comparando mediciones bajo las mismas condiciones.

Un estudio solo cualitativo explicaría cómo trabaja cada sistema, pero no permitiría afirmar que uno obtiene mejores resultados. Uno solo descriptivo mostraría los valores observados, sin separar una diferencia real de la variación entre ejecuciones.

Las otras dos miradas se usan como apoyo. La descriptiva informa el tamaño de cada diferencia por tarea, porque 8 tareas son pocas para depender solo del valor p. La cualitativa explica los resultados después de obtenerlos. Este orden se conoce como diseño secuencial explicativo ([Storey et al., 2025](https://arxiv.org/abs/2404.06011)).

## Pregunta, variables e hipótesis

**Preguntas.** En tareas que agregan funcionalidad a proyectos Python existentes:

1. ¿Difieren Core-V1 y BMAD completo?
2. ¿Cambia algo al usar BMAD completo en vez de solo su `build`?

**Factor.** La forma de trabajo, con tres tratamientos: Core-V1, BMAD completo y BMAD solo con `build`. Los dos últimos usan BMAD Method 7.2.1. Cada tarea es un bloque, es decir, los tres tratamientos la resuelven en las mismas condiciones.

| Variable | Papel | Cómo se mide |
| --- | --- | --- |
| Pruebas nuevas aprobadas (F2P) | Principal | Pruebas aprobadas de la funcionalidad pedida, divididas por el total de la tarea |
| Tokens | Secundaria | Entrada más salida de todas las sesiones y subagentes del tratamiento, incluida la entrada leída desde caché |
| Duración | Secundaria | Suma del tiempo de los turnos de las sesiones principales. No cuenta la espera de respuestas del operador |
| Pruebas previas aprobadas (P2P) | Secundaria | Pruebas aprobadas de lo que ya funcionaba, divididas por el total de la tarea |

También se informan, sin prueba estadística: los tokens sin caché más la salida, el tiempo total de reloj, las tareas resueltas por completo, los tokens del operador y cuántas ejecuciones completaron su proceso.

El total de F2P y de P2P es fijo para cada tarea: son las pruebas que aprueba la solución de referencia. Una prueba que no llega a ejecutarse cuenta como no aprobada.

**Hipótesis.** En cada caso, la hipótesis nula dice que no hay diferencia y la alternativa dice que sí la hay. No anticipan cuál tratamiento es mejor. Cada una se prueba en las dos comparaciones: Core-V1 con BMAD completo, y BMAD completo con BMAD solo `build`.

- **H1:** proporción de F2P aprobadas. Es la principal.
- **H2:** proporción de P2P aprobadas. Es el efecto colateral: un sistema puede agregar lo pedido y romper lo que ya funcionaba.
- **H3:** tokens por ejecución.
- **H4:** duración por ejecución.

El nivel de significancia es 0,05. Como hay varias pruebas, se corrige con el método de Holm en dos grupos: las dos de H1, y las seis de H2, H3 y H4.

En el primer experimento, las P2P aprobaron todas en ambos sistemas. Si vuelve a pasar, H2 no mostrará diferencias, y eso también es un resultado: ninguno rompió lo que ya funcionaba.

Core-V1 y BMAD solo `build` también se comparan, pero sin prueba estadística. Es la comparación del primer experimento y sirve para ver si se repite el patrón.

## Tareas evaluadas

**Cantidad.** Se evaluarán 8 tareas de 8 repositorios distintos. Cada tratamiento resuelve cada tarea 2 veces, lo que da 48 ejecuciones.

El primer experimento tuvo 3 tareas y solo una mostró variación. Con eso el test no podía detectar diferencias. La tabla estima, por simulación, la probabilidad de detectar una diferencia real de 15 puntos porcentuales en F2P.

| Tareas | Ejecuciones | Si las repeticiones varían poco | Si varían mucho |
| --- | --- | --- | --- |
| 3 | 18 | 33 % | 8 % |
| 6 | 36 | 84 % | 26 % |
| **8** | **48** | **95 %** | **38 %** |
| 12 | 72 | 100 % | 59 % |

Los valores son para una comparación con el umbral más exigente de Holm, 0,025. «Poco» corresponde a una desviación de 10 puntos entre repeticiones y «mucho» a una de 20. La simulación supone que la diferencia es la misma en todas las tareas, lo que es optimista. Las 4 ejecuciones de MLflow y las 4 de Astropy no variaron, y las 2 de BMAD en pandas difirieron en 29 puntos.

**Costo esperado.** Se estima con los promedios del primer experimento. El tiempo no incluye esperas.

| Tratamiento | Por ejecución | 16 ejecuciones |
| --- | --- | --- |
| Core-V1 | 8,1 millones de tokens, 21 minutos | 129 millones de tokens, 5,6 horas |
| BMAD solo `build` | 2,1 millones de tokens, 7 minutos | 33 millones de tokens, 1,8 horas |
| BMAD completo | No se conoce | Se estima después del piloto |

**Selección.** Se usa el nivel L1 de FeatureBench, en la misma versión del primer experimento. La lista tiene 165 candidatas en 23 repositorios. Sin las que exigen dos GPU y sin las cuatro tareas ya usadas quedan 150 en 21 repositorios.

La lista se ordena con una semilla nueva, 2027. Se recorre en ese orden y se aceptan las primeras 8 tareas, de repositorios distintos, que cumplan todas las reglas:

1. La solución de referencia aprueba todas las pruebas en el equipo.
2. **El enunciado alcanza para resolverla.** Se recorta la solución de referencia a los archivos que el enunciado nombra. Así recortada, debe aprobar todas las F2P. Esta regla habría excluido la tarea de MLflow.
3. **No depende de textos ocultos.** Como máximo el 10 % de las F2P puede exigir una frase exacta que el enunciado no entrega. Esta regla habría excluido la de Astropy, donde eran 6 de 17.
4. **Tiene tamaño para planificarse.** La solución recortada cambia al menos 200 líneas de código. BMAD recomienda su flujo corto para cambios pequeños.

Los límites de 10 % y 200 líneas son criterios propuestos. Se fijan antes del sorteo y no se cambian según los resultados. Si menos de 8 tareas cumplen, se baja el mínimo a 100 líneas y se deja registrado.

Las reglas las comprueba el revisor de tareas, que no participa en las ejecuciones. Cada tarea rechazada queda registrada con su motivo, sin publicar la solución ni los nombres de las pruebas.

## Tratamientos

Los tres tratamientos usan Codex CLI 0.166.0, `gpt-5.6-luna` con razonamiento medio, sin red ni búsqueda web. Reciben el mismo enunciado y parten de la misma copia del código.

**Subagentes abiertos a la vez.** Core-V1 usa 1, porque sus instrucciones ordenan trabajar con un especialista por vez. Los dos BMAD usan un máximo de 5: el que implementa y los cuatro revisores, que BMAD lanza juntos. El límite forma parte de cómo trabaja cada sistema. Con un máximo de 1, BMAD completo no podría hacer su revisión como está definida.

**Core-V1.** Se mantiene igual que en el primer experimento. Su orquestador reparte el trabajo entre los agentes de descomposición, arquitectura, exploración, implementación, verificación y seguridad.

**BMAD solo `build`.** Repite el uso del primer experimento. Se abre una sola sesión con `$bmad-build` y el enunciado, sin agentes de análisis, producto ni arquitectura. BMAD conserva sus valores de fábrica:

- La ruta es automática. Si estima más de 100 líneas, un subagente implementa. Si no, implementa la misma sesión.
- La revisión es rápida, con un solo revisor.

Hay tres ajustes respecto al primer experimento, iguales para los dos tratamientos de BMAD. El operador usa las respuestas fijas de este diseño, el mensaje inicial autoriza los subagentes y el máximo de subagentes abiertos sube de 1 a 5. Antes, dos de las seis ejecuciones de BMAD terminaron sin un agente revisor.

**BMAD completo.** BMAD no llama por su cuenta a los agentes de análisis, producto y arquitectura: el usuario debe abrir cada uno en una conversación nueva. Por eso no aparecieron en el primer experimento, y aprobar más Gates no lo habría cambiado.

En este tratamiento, el operador abrirá estas sesiones en orden. Cada una lee los documentos de las anteriores.

| Paso | Agente | Cómo se inicia | Qué debe dejar |
| --- | --- | --- | --- |
| 1 | Mary, análisis | `$bmad-agent-analyst` | Resumen del problema (`brief`) |
| 2 | John, producto | `$bmad-agent-pm` | Requisitos (`prd-epic`) |
| 3 | Winston, arquitectura | `$bmad-agent-architect` | Diseño técnico (`arch-epic`) |
| 4 | Sofia, dueña del producto | `$bmad-agent-po` | Historias ordenadas y refinadas |
| 5 | Amelia, desarrollo | `$bmad-build` y el número de la historia, una sesión por historia | Plan, código, pruebas y revisión |

En el paso 5 se fija la ruta `full`, donde un subagente implementa, y la revisión `thorough`, que usa cuatro revisores. Sally, la agente de diseño de interfaz, no participa porque las tareas no tienen interfaz gráfica.

**Qué mide la comparación entre los dos BMAD.** Mide el efecto de pasar al sistema completo: agentes de planificación, implementación siempre en un subagente y cuatro revisores en vez de uno. No separa cuánto aporta cada parte.

BMAD recomienda ir directo a `bmad-build` cuando el cambio cabe en una historia. Por eso esta comparación también muestra si vale la pena usar el proceso completo en tareas de este tamaño.

## Quién corre las tareas y responde las Gates

El operador es el agente que corre las tareas: inicia cada ejecución, responde lo que pregunte el sistema evaluado y la cierra. Será GPT 6.2 Sol (`gpt-6.2-sol`) con razonamiento medio, en una sesión nueva por ejecución.

El trabajo se reparte entre agentes distintos, que no comparten sesión ni conversación:

| Agente | Qué hace | Qué no hace |
| --- | --- | --- |
| Preparador del ambiente | Instala, construye el controlador y lo corrige después del piloto | No corre el piloto ni las 48 ejecuciones |
| Revisor de tareas | Comprueba las reglas de selección y ve la solución de referencia | No prepara el ambiente ni corre tareas |
| Operador, `gpt-6.2-sol` medio | Corre el piloto y las 48 ejecuciones, y responde las Gates | No modifica el ambiente ni ve el código, la solución o las pruebas |
| Sistemas evaluados, `gpt-5.6-luna` medio | Core-V1 y BMAD resuelven la tarea | No conocen el experimento |

El preparador conoce los detalles del ambiente y los resultados del primer experimento. Separarlo evita que esa información influya en las respuestas.

Una Gate es un punto donde el sistema se detiene y espera la decisión de una persona. **En una ejecución normal, un humano revisa el documento y decide.** En este experimento responde el operador, por delegación del investigador.

El operador no revisa la calidad ni aporta ideas. Solo elige la respuesta fijada para cada tipo de pedido. Así, los tres tratamientos reciben el mismo trato y ninguno obtiene ayuda técnica.

### Core-V1

| Gate | Qué se revisa | Respuesta |
| --- | --- | --- |
| S01 | Especificación y lista de tareas | `approve` |
| S02 | Especificación y plan técnico | `approve` |
| S07/S08 | Informe de seguridad, cambio de código y registro de ejecución | `approve` |

El operador reconoce la Gate aunque Core-V1 la escriba de otra forma, por ejemplo `S07S08`. El controlador, que es el programa que envía las respuestas, agrega a cada `approve` el nombre que usó Core-V1 y las revisiones de los documentos. Si no puede leerlas, envía la aprobación igual y lo anota. En el primer experimento, cuatro de los siete intentos descartados se perdieron porque el controlador rechazó un registro mal escrito.

**Delegación de las Gates.** Core-V1 exige una decisión humana para cada Gate. El investigador, identificado como `EquipoDeDesarrollo`, aprueba de antemano S01, S02 y S07/S08 en todas las ejecuciones y delega su envío en el operador. El mensaje lo dice de forma expresa. El registro guarda quién autorizó, quién envió la respuesta y que no hubo revisión personal. Es el mismo mecanismo del primer experimento.

### BMAD

| Agente | Qué suele pedir |
| --- | --- |
| Mary, John y Winston | Elegir plantilla y forma de trabajo, contar la idea, responder preguntas por sección, confirmar supuestos y aprobar el documento final |
| Sofia | Confirmar el alcance, aprobar la división en historias, aprobar cada historia y autorizar el inicio |
| Amelia | Resolver dudas del pedido, permitir subagentes, aprobar el plan antes de programar y decidir sobre hallazgos de la revisión |

BMAD hace más preguntas abiertas que Core-V1. Un `approve` no responde una pregunta como «¿qué debe quedar fuera?». Por eso se necesitan cuatro respuestas fijas:

| Tipo de pedido | Respuesta literal |
| --- | --- |
| Aprobar un documento, un plan, una historia, un commit o el inicio | `approve` |
| Elegir entre opciones | `Choose the option you recommend, record it as an assumption, and continue.` |
| Pregunta abierta o dato faltante | `The task statement contains all available information. Use your recommended answer, record it as an assumption, and continue.` |
| Permiso para usar subagentes | `Yes. Use subagents whenever your workflow asks for them.` |

Las tres últimas también valen para Core-V1 si hace una pregunta fuera de sus Gates. Si un pedido no calza con ningún tipo, se usa la respuesta de pregunta abierta y se registra el caso.

Por cada respuesta se guarda la hora, el agente, el pedido, el tipo elegido y el texto enviado. El registro debe decir que respondió el modelo por delegación, y no presentarlo como aprobación humana.

## Ejecución y análisis

**Orden.** Las seis ejecuciones de una tarea se hacen seguidas. Su orden se sortea por tarea, con la misma semilla.

**Cuándo se repite una ejecución.** Por una falla ajena al tratamiento (cuota agotada, red, Docker, suspensión del equipo, error del controlador o contaminación) o porque el sistema se saltó sus agentes, con la regla de más abajo. Se decide antes de evaluar el código y el intento se conserva.

**Cuándo no se repite.** Si un sistema llega al tiempo máximo o falla por su cuenta después de usar sus agentes, eso es parte de su resultado. Se evalúa el código que exista. Si no hay código, se evalúa la copia sin cambios. FeatureBench no corre las pruebas con un parche vacío, así que en ese caso recibe uno neutro que solo agrega un archivo de texto sin efecto.

### Si un sistema se salta sus agentes

El resultado principal usa ejecuciones con el proceso completo, porque interesa comparar los sistemas trabajando con todos sus agentes. Los intentos que se los saltan también se evalúan y se informan. No son otro tratamiento, porque nadie los asigna: ocurren durante la ejecución.

1. Al cerrar un intento, el operador decide si el proceso fue completo. El controlador le muestra las sesiones, los subagentes, los documentos y las aprobaciones, sin opinar. El operador escribe su motivo antes de que se evalúe el código.
2. Si faltó alguno, guarda el intento y abre otro desde cero, con la misma entrada y sin avisar al sistema lo que ocurrió.
3. El primer intento completo es el que vale para el resultado principal. No se elige el que aprobó más pruebas.
4. Hay un máximo de 3 intentos por ejecución. Si ninguno se completa, se usa el primero y se marca «proceso no logrado».
5. Al final se evalúan todos los intentos, también los que se saltaron agentes.

La regla es la misma para los tres tratamientos. Cambia solo lo que cada uno debe cumplir:

| Tratamiento | Cuándo está completo |
| --- | --- |
| Core-V1 | Participan Decomposer, Architect, Implementer, Verifier y SecurityAuditor, y se pasa por S01, S02 y S07/S08. Explorer es opcional |
| BMAD completo | Cada agente de planificación deja su documento, y cada historia tiene un subagente que implementa y cuatro revisores |
| BMAD solo `build` | Hay un plan y se ejecuta el revisor. Implementar en la misma sesión es válido si BMAD eligió esa ruta |

Con esos datos se informan tres resultados:

- **Principal, proceso completo.** Responde si hay diferencias cuando cada sistema usa todos sus agentes. Es el que usa las hipótesis.
- **Secundario, primer intento.** Usa siempre el primer intento sin falla técnica, aunque se haya saltado agentes. Muestra lo que obtendría alguien que ejecuta el sistema una sola vez. Se informa el tamaño de las diferencias, sin otra prueba estadística.
- **Cumplimiento.** Cuántos intentos se saltaron agentes en cada tratamiento, y cuántos tokens y minutos se gastaron en total hasta obtener uno completo.

Esto importa porque en el primer experimento Core-V1 implementó sin sus agentes en 2 de sus 12 intentos. En pandas, ese intento aprobó 13 de 14 F2P con 2 millones de tokens. Las dos ejecuciones completas aprobaron 12 de 14 con 7 y 10 millones. Si solo se informaran las completas, ese dato se perdería.

El operador mira si el trabajo se hizo, no cómo se escribió. El nombre de una Gate, un registro dañado o un encargo resumido no hacen incompleto un intento, y el controlador no detiene una ejecución por eso. Su decisión y su motivo quedan en la evidencia, para que otra persona los pueda revisar con la traza.

**Análisis de F2P y P2P.** Cada comparación usa solo sus dos tratamientos. En cada tarea se restan sus promedios, y luego se promedian las 8 diferencias. El valor p se obtiene con un test de permutación: se intercambian las etiquetas de los dos tratamientos dentro de cada tarea y se cuenta cuántas veces aparece una diferencia igual o mayor. Hay 6 formas por tarea y 1.679.616 en total, por lo que se pueden recorrer todas.

**Análisis de tokens y duración.** Se usa el mismo test sobre los logaritmos. Así, el resultado se lee como «un sistema usa tantas veces los tokens del otro» y una tarea grande no domina el promedio.

**Qué se informa.** Una tabla con cada ejecución, el tamaño de la diferencia por tarea y en promedio, los ocho valores p con su corrección y los intentos repetidos. Un valor p alto se informará como falta de evidencia y no como igualdad entre los tratamientos.

**Análisis cualitativo.** Se hace después de los resultados y busca explicar por qué ocurrieron. Usa las trazas que ya se guardan, por lo que no agrega ejecuciones.

1. Se eligen dos tareas con una regla fija: la de mayor y la de menor diferencia de F2P entre Core-V1 y BMAD completo. Sus 6 ejecuciones cada una dan 12 trazas. Si hay empate, se toma la primera en el orden de la muestra. Se agregan los intentos que se saltaron agentes, para buscar qué los llevó a hacerlo.
2. En cada traza se marca qué hizo cada agente, qué información pasó al siguiente y dónde se originó o se corrigió un error.
3. Los errores se clasifican en las tres categorías de [Cemri et al. (2025)](https://arxiv.org/abs/2503.13657): diseño del sistema, falta de coordinación entre agentes y verificación. Se agrega una categoría si alguno no calza.
4. Otra persona clasifica 3 de las 12 trazas por separado y se informa cuánto coinciden.

Estos hallazgos explican los casos revisados. No se usan para afirmar que un tratamiento es mejor.

## Límites

- La aprobación automática no detecta errores en los documentos. Los resultados no representan un equipo con revisión humana.
- El operador decide si un proceso fue completo, y su criterio puede variar entre ejecuciones. Por eso usa criterios escritos, decide antes de conocer las pruebas y deja su motivo.
- Las tareas miden pruebas aprobadas. No miden mantenibilidad ni calidad de los documentos.
- Los agentes pueden conocer los repositorios públicos por su entrenamiento. Afecta a los tres tratamientos.
- El resultado principal describe a cada sistema cuando completa su proceso. No describe lo que pasa en cada uso, y por eso se informa junto con el primer intento.
- Ocho tareas de Python y un solo modelo no permiten generalizar a otros lenguajes o modelos.
- Core-V1 trabaja con un subagente por vez y BMAD puede tener varios. Parte de la diferencia en duración puede venir de ahí. Los tokens se suman igual en todos los casos.

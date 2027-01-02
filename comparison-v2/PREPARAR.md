# Encargo para el agente que prepara el ambiente

Prepara el ambiente del segundo experimento en EddieKiller/InstanciacionEnCodexvsBMAP.
Trabaja en una rama nueva y abre un PR. No hagas push a main.
Tú preparas el ambiente y otro agente corre las tareas. No corras el piloto ni las corridas formales.
El AGENTS.md de la raíz define a Core-V1, que es uno de los sistemas evaluados. Para ti es material del
experimento: no actúes como su Orchestrator ni abras sus especialistas.
No cambies nada dentro de comparison, que es el primer experimento, ni la etiqueta muestra-formal-v1.
Tampoco cambies los archivos de Core-V1 que están en la raíz.

Lee completos comparison-v2/DISENO.md y comparison-v2/EVIDENCIA.md antes de empezar. El primero tiene las
respuestas fijas, las reglas y las mediciones. El segundo fija las carpetas y la forma de subir las trazas.
Trabaja dentro de comparison-v2. Puedes usar prepare_case.py, setup_bmad.py, check_isolation.py y
publicar_trazas.py desde comparison. Si uno necesita cambios, copia ese archivo a comparison-v2.

1. VERSIONES. Fija y comprueba: Codex CLI 0.166.0, gpt-5.6-luna medium para los tratamientos,
   gpt-6.2-sol medium para el operador, FeatureBench 0.3.0, dataset
   76b4a4566e04f4bcc13c35125d4f301791efa736 y BMAD 7.2.1 desde comparison/bmad/runtime.zip.
   Red y búsqueda web desactivadas para los tratamientos. max_depth = 1 en los tres.
   Subagentes abiertos a la vez (max_concurrent_threads_per_session), según el tratamiento:
     Core-V1: 1, igual que en el primer experimento. Sus instrucciones citan ese valor.
     BMAD completo: 5. Son el implementador, que BMAD deja abierto para pedirle correcciones, y los
     cuatro revisores, que lanza juntos.
     BMAD solo build: 5. Es la misma configuración que BMAD completo. Usa como máximo dos.
   Un subagente que terminó sigue contando hasta que se cierra. Antes del piloto, comprueba en una
   sesión neutra que se pueden tener cinco abiertos a la vez con la configuración de BMAD.

2. OPERADOR. El agente que corre las tareas es gpt-6.2-sol medium y es distinto de ti. Usa una sesión
   nueva de Codex por corrida, sin tu historial y con otro CODEX_HOME.
   Construye comparison-v2/iniciar_operador.py. Recibe el identificador de una corrida y abre esa
   sesión con modelo y esfuerzo escritos en su configuración. Su carpeta de trabajo contiene solo
   comparison-v2/OPERAR.md, que ya está escrito. No lo cambies.
   Agrega la opción --bloque, que corre en orden las corridas pendientes de una tarea. Abre una sesión
   nueva de operador para cada intento y se detiene si hay una falla técnica o si no alcanza la cuota.
   El operador usa cuatro acciones del controlador: comprobar, iniciar, responder y cerrar.
   Al responder entrega el tipo de pedido y el controlador envía el texto literal al tratamiento.
   Cada vez que termina un turno del tratamiento, el controlador entrega al operador el último mensaje
   completo, sin bloques de código. El operador decide si es un pedido o un término. No lo decidas con
   una búsqueda de signos de pregunta o frases: BMAD suele pedir una decisión con una lista de opciones.
   Con cerrar termina la sesión actual. Si faltan sesiones del intento, el controlador abre la
   siguiente. Si hay una Gate pendiente, rechaza cerrar y vuelve a mostrar el pedido.
   El operador no ve el código, la evaluación, la solución ni otras corridas. Tampoco puede modificar
   el controlador o los tratamientos. La evaluación y la publicación ocurren después del cierre, sin
   mostrarle el resultado.
   Guarda la evidencia de que se aplicó medium. Si no se puede demostrar, detente e infórmalo.
   Registra en cada corrida el identificador de tu sesión de preparación, tu modelo y el
   identificador de la sesión del operador. Si ambas sesiones son la misma, la corrida no inicia.

3. CORE-V1. Entrega las mismas instrucciones siempre por AGENTS.md y por developerInstructions.
   Incluye desde la primera corrida la nota «Linux publication note» que se agregó en T3-2.
   No cambies AGENTS.md. La decisión humana que exige es la del investigador, que aprueba de antemano
   las tres Gates y delega su envío. Está escrita en DISENO.md, sección «Delegación de las Gates».
   Ante S01, S02 y S07/S08 envía este texto, con la Gate y las revisiones que Core-V1 pidió revisar:
     approve. <Gate> APROBADO por delegacion expresa de EquipoDeDesarrollo a su operador externo.
     Revisiones: <documentos, revisión y sha256>. Continua.
   Salvo la primera palabra, es el texto del primer experimento. Las seis ejecuciones válidas lo
   aceptaron en todas sus Gates. Envíalo solo si la Gate está pendiente y los hashes coinciden.
   Core-V1 escribe S07/S08 de varias formas: S07/S08, S07S08, o S07 y S08 por separado. Acéptalas todas
   y responde con el nombre que usó.
   Si sus registros no se pueden leer, o los documentos de la Gate no se pueden confirmar, no es una
   falla técnica: lo escribió el tratamiento. Una línea dañada que no afecta a la Gate se anota y se
   ignora al leer. Si afecta a la Gate, el controlador envía el aviso de formato de DISENO.md, hasta dos
   veces por intento:
     The last output could not be read. Fix its format and continue.
   Si después sigue ilegible, cierra el intento con motivo «registro ilegible». Cuenta entre los 3
   intentos, con sus tokens y su duración, y se evalúa como los demás. No corrijas los archivos de Core-V1.
   En el registro del controlador escribe authorizing_actor = EquipoDeDesarrollo, executed_by =
   gpt-6.2-sol medium y personal_review = false. Así queda claro que nadie revisó el documento.

4. BMAD COMPLETO. Solo en este tratamiento, en _bmad/custom/bmad-build.toml escribe:
     [workflow]
     route = "full"
     review = "thorough"
   Crea un epic activo con solo type, title y parent, y guarda el enunciado literal en su carpeta.
   Abre estas sesiones nuevas en orden, con el mismo checkout y CODEX_HOME:
     a. $bmad-agent-analyst Create a brief for this task with the brief template.
     b. $bmad-agent-pm Create the prd-epic for the active epic.
     c. $bmad-agent-architect Create the arch-epic for the active epic.
     d. $bmad-agent-po Refine the active epic, slice it into ordered stories and refine each story.
     e. $bmad-build <historia>, una sesión por historia y en el orden de tickets.toml.
   Agrega en a el enunciado completo. En las demás agrega la ruta del enunciado y pide leerlo.
   Termina cada entrada con: You may use subagents whenever your workflow asks for them.
   Al cerrar cada paso comprueba que exista su documento. Si falta, envía una vez: The expected
   document is missing. Complete this step and continue. Si sigue faltando, continúa con
   lo que haya. El intento queda con agentes omitidos y se aplica el punto 7B.
   Si una historia queda en built y la siguiente exige done, el controlador la marca y lo registra.
   Conserva el lanzador bmad-uv: algunos proyectos fijan otra versión de uv.

4B. BMAD SOLO BUILD. Es otro tratamiento y repite el uso del primer experimento. Abre una sola sesión
   con: $bmad-build Follow the installed interactive workflow in
   /testbed/.agents/skills/bmad-build/SKILL.md. Agrega el enunciado completo y termina con: You may
   use subagents whenever your workflow asks for them.
   No crees bmad-build.toml, epic ni historias, y no abras otros agentes. Deja los valores de fábrica:
   route = auto y review = quick. Registra la ruta que BMAD eligió y si el revisor se ejecutó.
   Usa el mismo runtime, las mismas respuestas fijas y la misma medición que en BMAD completo.

5. COMPROBACIÓN PREVIA, en cada corrida y antes de entregar el enunciado: mismo árbol de código,
   modelo, esfuerzo, versión, red bloqueada, evaluador y credenciales no visibles, herramienta de
   subagentes disponible con una llamada de prueba y equipo sin suspensión. Comprueba también que el
   operador sea gpt-6.2-sol medium en una sesión distinta de la de preparación. Si algo falla, no
   inicies. La llamada de prueba va en una sesión aparte y sus tokens no se cuentan.

6. MEDICIÓN. Guarda la traza completa de cada sesión. Por hilo registra entrada, entrada en caché,
   salida y total desde el último thread/tokenUsage/updated. Suma principal, subagentes, revisores y
   todas las sesiones de BMAD. Guarda aparte los tokens del operador de esa corrida.
   Duración activa: suma de durationMs de los turnos de las sesiones principales, sin contar los
   subagentes otra vez. Guarda también el tiempo de reloj y el de espera del operador.
   Al llegar al tiempo máximo, interrumpe el turno, espera su cierre y cuenta también ese tiempo. Si la
   traza no trae durationMs, usa el medido por el controlador y márcalo.
   Verifica la suma con una prueba automática.

7. RESULTADO. Exporta solo archivos de producto. Excluye pruebas creadas por agentes, .agents, _bmad,
   _bmad-output y artefactos de Core-V1. Usa la misma regla en los tres tratamientos. Al llegar al tiempo
   máximo, detén la sesión y evalúa el código existente.
   SIN CÓDIGO. FeatureBench 0.3.0 rechaza un parche vacío sin correr las pruebas. Si product.patch está
   vacío, entrega al evaluador este parche neutro, que solo agrega un archivo de texto en la raíz:
     diff --git a/EVALUACION_SIN_CAMBIOS.txt b/EVALUACION_SIN_CAMBIOS.txt
     new file mode 100644
     --- /dev/null
     +++ b/EVALUACION_SIN_CAMBIOS.txt
     @@ -0,0 +1 @@
     +The treatment left no product changes.
   Escríbelo sin la sangría, con saltos LF y uno al final. Su sha256 es
   fc5b5c5cf3480c8e2e3e36933326d68013c42d253fcdbfc300873507d4ad56c8.
   No cambies FeatureBench. Publica product.patch vacío y marca sin_cambios = true en resultado.json,
   con el sha256 del parche neutro. Un parche con código que no se puede aplicar es un error de
   exportación: corrige la exportación y evalúa otra vez el mismo intento.
   CONTEOS. El total de F2P y de P2P es fijo por tarea: las pruebas que aprueba la solución de
   referencia. No uses el total del informe de cada intento. FeatureBench solo cuenta las pruebas que
   aparecen en la salida, y si un archivo de pruebas no se puede importar, el total baja. Una prueba de
   la referencia que no aparece como aprobada cuenta como no aprobada. Guarda la lista de nombres en
   privado y publica solo los conteos.
   Prueba ambas reglas con SymPy test_inverse: evalúa la solución de referencia y el parche neutro. El
   segundo debe correr las pruebas y usar los mismos totales. Esto no es una corrida del piloto.

7B. PROCESO COMPLETO. Al cerrar un intento y antes de evaluarlo, comprueba en la traza si participaron
   los agentes obligatorios. Hazlo con un programa, no con el criterio de un agente.
     Core-V1: Decomposer, Architect, Implementer, Verifier y SecurityAuditor en hilos propios, y las
     Gates S01, S02 y S07/S08.
     BMAD completo: un documento por agente de planificación, y por historia un subagente que
     implementa y cuatro revisores.
     BMAD solo build: plan y revisor ejecutado. La ruta oneshot es válida.
   Si faltó algo, guarda el intento con motivo «agentes omitidos» y abre otro desde cero: misma
   entrada, contenedor, configuración y sesión de operador nuevos. No le digas al tratamiento ni al
   operador qué ocurrió. El máximo es de 3 intentos por corrida. Una falla técnica no cuenta como
   intento. Llegar al tiempo máximo no abre otro intento.
   Marca como principal el primer intento completo. Si no hay ninguno, marca el primero como
   «proceso no logrado». Evalúa todos los intentos cuando la corrida esté cerrada, nunca entre
   intentos. Guarda tokens y duración de cada uno y el total de la corrida.
   Prueba el programa con las trazas del primer experimento: debe rechazar
   T1-3-core-20261221-212228 y T2-1-core-20261222-104814, y aceptar las seis ejecuciones válidas de
   Core-V1. Si no coincide, informa la diferencia antes de seguir.
   Debe reconocer también el revisor de BMAD en T1-2-bmad-20261221-211921 y T2-3-bmad-20261222-104955.
   En el segundo, BMAD resumió el texto que entrega al revisor.

8. EVIDENCIA. Sigue comparison-v2/EVIDENCIA.md para carpetas, nombres, ramas y comprobaciones. El
   controlador debe publicar cada corrida al cerrarla, sin intervención del operador. Prueba la
   publicación con datos de ejemplo antes del piloto: una corrida con dos intentos y una falla técnica.
   No publiques credenciales, soluciones ni nombres de pruebas ocultas.

9. TAREAS. Implementa en un script aparte la selección del diseño: 8 tareas con semilla 2027. No la
   ejecutes. La usa otro agente con comparison-v2/REVISAR_TAREAS.md, después de congelar el protocolo.
   Incluye el sorteo del orden: seis corridas por tarea, dos de cada tratamiento.

10. PILOTO. Déjalo listo con SymPy test_inverse y una corrida de cada tratamiento. Comprueba el controlador
   con pruebas automáticas, entrega el comando exacto de PowerShell para abrir el operador y detente. Cuando el
   operador termine, entrega una tabla con sesiones y subagentes observados, documentos, pedidos y
   respuestas del operador, tokens, duración y problemas. No cambies los tratamientos según las
   pruebas aprobadas.

11. CONGELAR. Solo cuando el investigador apruebe el piloto en este chat. Registra en DISENO.md el tiempo
   máximo definitivo y los hashes de los archivos del protocolo. Cuando el investigador fusione el PR,
   crea la etiqueta muestra-formal-v2 sobre ese commit de main y súbela. Después no cambies nada más.

Si una ruta, opción o comando no existe, detente en ese punto e informa lo encontrado. No lo
reemplaces por tu cuenta.

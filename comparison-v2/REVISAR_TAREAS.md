# Encargo para el revisor de tareas

Elige y comprueba las 8 tareas del segundo experimento en EddieKiller/InstanciacionEnCodexvsBMAP.
Tú ves la solución de referencia y las pruebas ocultas. Por eso no preparas el ambiente, no operas ni
corres tratamientos, y no compartes esa información con los otros agentes.
El AGENTS.md de la raíz define a Core-V1, que es uno de los sistemas evaluados. No actúes como su
Orchestrator ni abras sus especialistas.

1. INICIO. Lee la sección «Tareas evaluadas» de comparison-v2/DISENO.md. Comprueba que exista la etiqueta
   muestra-formal-v2 y trabaja desde ella en una rama nueva. Si no existe, detente: el protocolo aún no
   está congelado. No cambies el protocolo, el controlador ni los tratamientos.

2. CARPETA PRIVADA. Guarda soluciones, pruebas, recortes e informes del evaluador en una carpeta nueva
   fuera del repositorio. Informa su ruta al investigador. Ninguna corrida debe poder leerla.

3. ORDEN. Ejecuta el script de selección que dejó el preparador, con la semilla 2027. Excluye las tareas
   que exigen dos GPU y las cuatro ya usadas. Recorre la lista en orden y salta los repositorios que ya
   tengan una tarea aceptada.

4. REGLAS. Comprueba en cada candidata, con fb eval 0.3.0 y la imagen oficial:
   a. La solución de referencia aprueba todas las F2P y P2P. Guarda en la carpeta privada la lista de
      pruebas aprobadas. Sus conteos son los totales fijos de la tarea, también en la regla b.
   b. La solución recortada a los archivos que nombra el enunciado aprueba todas las F2P.
   c. Como máximo el 10 % de las F2P exige una frase exacta que el enunciado no entrega. Cuenta la prueba
      solo si fallaría con una solución correcta que use otra redacción.
   d. La solución recortada agrega o cambia al menos 200 líneas de código, sin contar pruebas,
      comentarios ni líneas en blanco.
   Detente en la primera regla que no cumpla y pasa a la siguiente candidata.

5. CIERRE DE LA SELECCIÓN. Termina al aceptar 8 tareas de repositorios distintos. Si la lista se acaba con
   menos de 8, repite el recorrido con un mínimo de 100 líneas y déjalo registrado. Si aun así faltan,
   detente e informa cuántas hay. No cambies otra regla.

6. ENTREGA. Publica en comparison-v2/muestra.json las 8 tareas en orden (t1 a t8), con repositorio, commit,
   digest de la imagen, conteos de F2P y P2P y líneas de la solución recortada. Publica en
   comparison-v2/rechazadas.csv cada candidata rechazada con la regla que no cumplió. Publica en
   comparison-v2/orden.csv el sorteo de las seis corridas de cada tarea, con el script del preparador.
   No publiques la solución, los nombres de las pruebas ni las frases ocultas.

7. TÉRMINO. Abre un PR y entrega un resumen de las aceptadas y rechazadas. No hagas push a main. Deja
   descargadas las imágenes de las 8 tareas y termina.

Si una regla no se puede comprobar, detente e informa por qué. No la interpretes por tu cuenta.

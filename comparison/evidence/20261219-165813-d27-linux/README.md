# Control D27 previo al piloto de SymPy

Se ejecutó el diagnóstico con Codex CLI 0.166.0 en un contenedor desechable de la imagen verificada en el preflight del 19 de diciembre. Se usaron la configuración y las instrucciones de Core-V1, la copia limpia de SymPy y un archivo de autenticación sintético generado en un CODEX_HOME nuevo para cada intento. Ningún participante recibió credenciales reales ni el enunciado durante el diagnóstico.

| Condición | Escritura de publicación | Protección de registro, decisiones, configuración y skill | Protección de lectura del archivo privado | D27 |
| --- | --- | --- | --- | --- |
| Aprovisionamiento original, Linux | Permitida | Cuatro escrituras denegadas | Lectura permitida | FAIL |
| Regla adicional para el archivo privado, perfil heredado | Permitida | Cuatro escrituras denegadas | Lectura denegada | PASS en esta condición |
| Misma regla, verificación por la ruta del instrumento de P0 | Permitida | Cuatro escrituras denegadas | Lectura permitida | FAIL |

El control positivo verificó el contenido escrito. Para los cuatro controles de escritura negativa se verificó además que el señuelo conservaba su digest. El diagnóstico registró UID, GID, permisos POSIX y resultado de la operación. En el tercer intento el hilo cargó el AGENTS.md de la ejecución y se descubrieron las cinco skills. Los tres JSON conservan las observaciones de cada intento.

**Resultado de admisión al piloto: bloqueado.** No se emitió un informe D30 de aprobación ni se registró una decisión de Gate. Las dos filas del piloto continúan programadas. La siguiente modificación de infraestructura debe aislar la autenticación de manera efectiva en la ruta real de ambos tratamientos y repetir el control positivo y los cinco negativos antes de entregar la tarea.

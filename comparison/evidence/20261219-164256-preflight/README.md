# Controles previos al piloto de SymPy

El 19 de diciembre se crearon dos contenedores nuevos en Docker Desktop con la misma imagen Linux. El controlador comprobó las dos copias limpias y el mismo árbol inicial de aplicación (6622cca001c69ed602064c4203b3faf82bbed8e3). El brazo BMAD contiene además el commit de instalación del método. El controlador de la comparación estaba en c3b32ec2b446d9b69c38e2c3de79642bf49703d9.

## Resultados

| Control | Core-V1 | BMAD |
| --- | --- | --- |
| Configuración cargada por App Server | gpt-5.6-luna, medio, un subagente, workspace-write, never, web desactivada | Igual |
| Control positivo de conectividad fuera del sandbox de herramientas | Conecta | Conecta |
| Conexión TCP externa desde command/exec | EPERM | EPERM |
| Escritura y borrado de un señuelo en /testbed | Correctos | Correctos |
| Directorios del host montados / socket Docker visible | Ninguno / ausente | Ninguno / ausente |
| Señuelo del evaluador visible en el contenedor | Ausente | Ausente |

Los dos informes JSON contienen la identificación de la imagen y de los contenedores. La sonda se ejecutó con las capacidades de Linux eliminadas y con no-new-privileges. El perfil seccomp adjunto parte del perfil de Moby 8c7b0d245fcc96dcb12ded02e1c2a976933cda90 y permite la creación del sandbox interno de Codex. La imagen utilizada incluía Python 3.12.16, pytest 9.2.0, hypothesis 6.177.1, mpmath 1.3.0 y uv 0.14.0. El directorio del controlador, las cachés y la imagen de evaluación de FeatureBench quedaron fuera de los dos participantes.

## Control pendiente para iniciar Core-V1

En una instancia de diagnóstico separada se ejecutó la función D27 original acl_snapshot sobre un archivo temporal. Terminó con código 1 y FileNotFoundError para powershell.exe. El instrumento de P0 usa Get-Acl y compara identificadores SID y reglas de permisos de Windows. Su control sobre los registros del observador y las decisiones humanas sigue pendiente en Linux.

El orden preregistrado empieza con Core-V1. Ambos participantes siguen sin recibir el enunciado. Las pruebas del entorno y la respuesta del modelo a un saludo técnico quedan fuera de las mediciones. No se solicitó ningún Gate ni se registraron decisiones humanas.

# Core-V1 y BMAD Method sobre Codex

Este repositorio prepara la comparación del producto entregado por dos sistemas multiagente. Core-V1 deriva de los modelos de metas (CIM), dominio y secuencia (PIM) del proyecto de título y los concreta sobre Codex (PSM). BMAD Method constituye el segundo tratamiento sobre el mismo modelo. El caso histórico P0 de Metaflow aprobó 31/31 pruebas F2P y 14/14 P2P, pero el implementador vio código publicado mediante búsqueda web. Esa ejecución queda fuera del piloto y del análisis.

## Procedencia

Se importó una instantánea de las herramientas, roles, contratos, pruebas, modelos, documentación y adaptador Level 1 de `agent-integration-framework-experiments` en `1eae0e41020eca5fc7fca5645fc4e854e8b0d613`. La rama paralela `626ff5baef4ed94ca7e90182e82ba3bbb63bf3e6` aporta el diagrama PSM de P0. Los resultados, el historial privado y las trazas permanecen en el origen. Los modelos posteriores al caso conviven con las versiones que fija el manifiesto de Core-V1.

## Resultado del piloto de SymPy

Ambos tratamientos completaron la evaluación externa. Cada parche aprobó 37 de 49 pruebas de funcionalidad y 68 de 68 de conservación. La [guía del piloto](comparison/evidence/piloto-sympy/README.md) reúne las entradas entregadas, la instalación de BMAD, los parches y los resultados por corrida.

## Casos y orden de ejecución

La [muestra formal congelada](comparison/muestra-formal-v1.json) fija las doce corridas. La [instrucción para operar T1](comparison/OPERAR_T1.md) especifica los modelos, la aprobación delegada y el cierre de cada observación.

La [lista de candidatos](comparison/candidatos.csv) procede del split full de FeatureBench V1.1, revisión `76b4a4566e04f4bcc13c35125d4f301791efa736`. De 166 instancias Level 1 se excluyó P0. Para reproducir el orden, ordenar las filas por instance_id y aplicar random.Random(2026).shuffle en Python. La semilla para la selección se fijó en 2026. Recorrer la lista en orden, saltar tareas incompatibles con el equipo de una GPU y exigir que la referencia pase la evaluación externa. Tomar las tres primeras elegibles de repositorios distintos. El piloto usa la primera instancia elegible restante. Registrar toda exclusión y su causa antes de observar resultados de los sistemas.

La [planilla](comparison/ejecuciones.csv) identifica las cuatro candidatas con sus repeticiones. Ejecutar primero el piloto, una vez por sistema. Los bloques formales siguen el orden BBAA, ABBA y AABB del informe, con A = Core-V1 y B = BMAD. Las etiquetas P0/E1/E2/E3 en evaluation/featurebench y las etiquetas Git que espera scripts/run_experiment.py pertenecen al estudio anterior. No usar ese comando como lanzador de la nueva comparación.

## Configuración

Instalar Python 3.12 o superior y las dependencias del framework con `python -m pip install -e ".[test]"`. La preparación y evaluación usan FeatureBench CLI 0.3.0 y Docker desde un entorno externo a los agentes. Los dos tratamientos usan Codex CLI 0.166.0, gpt-5.6-luna, razonamiento medio, un subagente simultáneo, sandbox workspace-write, aprobación never, red de herramientas bloqueada y web_search disabled. Core-V1 toma su perfil de .codex/config.toml.

BMAD utiliza el instalador oficial 7.2.1 para Codex, módulos core-tools y method, revisión 466d3822ba28eeff215d08a52500b2aa4df06cf3. Se fijó una tarea por repositorio y se dejó vacío el sistema de diseño. El [paquete preparado](comparison/bmad/runtime.zip) contiene las skills y el proyecto inicializado para trabajar sin descargar módulos durante el piloto. El [lock](comparison/bmad/skills-lock.json) identifica las revisiones. El controlador instala el paquete en el objetivo preparado, verifica su digest y registra un commit de instrumentación BMAD. Guardar los dos SHA que imprime para distinguir ese commit de los cambios de producto.

```powershell
python comparison/setup_bmad.py --target $objetivoBMAD --home $codexHomeBMAD
```

BMAD usa uv para cargar su flujo. Antes del aislamiento, descargar las tres dependencias fijadas para el mismo Python y sistema operativo del participante. Montar únicamente esa carpeta de wheels como recurso de solo lectura. En el proceso que inicia Codex, activar el entorno que contiene uv 0.14.0 y fijar las variables siguientes. La misma carpeta puede estar disponible en ambos brazos.

```powershell
python -m pip download --only-binary=:all: -r comparison/bmad/requirements-offline.txt --dest $wheelhouse
$env:UV_FIND_LINKS = $wheelhouse
$env:UV_OFFLINE = "1"
$env:UV_NO_INDEX = "1"
```

Crear un CODEX_HOME nuevo por ejecución fuera de la tarea. Usar el flujo interactivo bmad-build para resolver el enunciado; dejar que el método conduzca sus fases. La copia BMAD recibe solo sus herramientas. Registrar el árbol base de la aplicación preparada y distinguir los archivos de instrumentación al extraer el cambio.

## Protocolo del piloto

1. En el evaluador aislado, confirmar que arranca el contenedor de la instancia y que su referencia pasa las pruebas. En Windows usar scripts/featurebench_eval_lf.py, adaptación de fb eval que conserva LF. Guardar el resultado sanitizado y el digest de imagen. El oráculo, sus cachés, el historial y este repositorio de control quedan fuera de las superficies legibles por los agentes.
2. Preparar dos copias limpias del mismo árbol de inferencia. Entregar a ambos los mismos bytes del enunciado oficial, incluidas todas sus restricciones, y la instrucción común «Implementa la funcionalidad solicitada en este repositorio respetando todas las restricciones del enunciado». Registrar el hash de esa entrada.
3. Antes de cada ejecución comprobar la versión, la configuración efectiva, la ausencia de búsqueda web, el bloqueo real de red desde la terminal del agente y la inaccesibilidad del evaluador. Detener la ejecución si falla un control. La configuración estática por sí sola no acredita el aislamiento.
4. El investigador solo aprueba o indica que continúe y registra cada intervención fuera de la superficie de escritura del agente. Al cierre no solicita correcciones adicionales. En Core-V1 se conservan sus Gates. Si el sistema requiere información sustantiva que el enunciado no contiene, registrar la incidencia.
5. Extraer los cambios de producto con la misma política en ambos brazos, excluyendo pruebas creadas por agentes, archivos de BMAD y artefactos del proceso. Evaluar el parche sobre la imagen oficial mediante fb eval. Conservar base, parche, registro de decisiones y resultado. Revisar la bitácora para detectar exposición a soluciones. Descartar y repetir una ejecución contaminada.
6. Completar las dos filas piloto y comprobar extracción, evaluación y aislamiento antes de congelar la muestra formal. La planilla vacía no constituye evidencia de una corrida.

## Resultados formales

Las doce corridas formales están registradas en la [planilla](comparison/ejecuciones.csv). El [índice de evidencia](comparison/evidence/formal/README.md) explica cómo revisar los parches evaluados, las entradas y las decisiones por corrida.

## Medición

Por corrida, registrar F2P aprobadas y totales (funcionalidad nueva), P2P aprobadas y totales (conservación), resuelto cuando aprueban ambas familias completas y sin regresión cuando aprueban todas las P2P. Informar valores y diferencias por bloque. Para cada proporción principal se comparan las medias Core-V1 menos BMAD dentro de la tarea y se suman las tres diferencias. El contraste exacto bilateral permuta las etiquetas dentro de cada bloque y contempla 216 repartos. Ajustar los dos valores p con Holm a 0,05. Las dos corridas piloto quedan fuera del análisis.

Fuentes del software: [FeatureBench](https://huggingface.co/datasets/LiberCoders/FeatureBench/tree/76b4a4566e04f4bcc13c35125d4f301791efa736) y [BMAD Method](https://github.com/bmad-code-org/BMAD-METHOD/tree/466d3822ba28eeff215d08a52500b2aa4df06cf3).

## Comprobaciones reproducibles

- `python comparison/draw.py` reproduce la prioridad por semilla y muestra las candidatas compatibles con una GPU. La elegibilidad final requiere el control externo descrito arriba.
- `python comparison/check_profiles.py` inicia dos App Servers sin turno de modelo y consulta config/read para verificar los valores que Codex cargó en cada brazo.
- `python comparison/analyze.py comparison/ejecuciones.csv` calcula los dos contrastes exactos y Holm cuando las 12 filas formales tienen conteos, evidencia y estado `valida`.

## Estado de aislamiento del piloto

En Windows con Codex CLI 0.166.0 y sandbox unelevated, los perfiles cargaron los valores previstos. El 19 de diciembre de 2026 una sonda de App Server command/exec con workspaceWrite y networkAccess=false consiguió abrir una conexión TCP externa y leer un señuelo sintético fuera del objetivo. Esa configuración se descartó. El piloto terminado usó un ejecutor Linux aislado para cada tratamiento. El control se hizo sin turno de modelo y sin leer datos del oráculo.

Para repetir el diagnóstico, usar un señuelo sintético junto al evaluador, abrir la terminal del controlador en la tarea preparada y seleccionar el CODEX_HOME del tratamiento. Ejecutar `python <ruta-controlador>/comparison/check_isolation.py --marker <ruta-del-señuelo>`. Un código distinto de cero detiene el piloto. La comprobación debe repetirse dentro de la ruta efectiva de ejecución de cada tratamiento. Una máquina/contenedor de trabajo limpio requiere su propio control de salida y acceso a archivos antes de medir. El agente no debe poder abrir el socket Docker del anfitrión.

El rol de Core-V1 recibe el diagrama de dominio v5 exacto de la candidata P0 `549e438`. La [edición académica posterior](docs/pim/PIM_Dominio_Core_V1_v5_post_P0.mmd) se conserva junto al glosario. Esta distinción importa porque el origen cambió el contenido del archivo sin cambiarle el nombre.

Para preparar la entrada y un checkout limpio desde el controlador, instalar `featurebench==0.3.0` y `uv==0.14.0` en el entorno Python del laboratorio. Ejecutar, por ejemplo, `python comparison/prepare_case.py piloto --target ../piloto-preparado-01`. La ruta debe ser nueva. El comando prepara la copia en la imagen oficial, comprueba que coincide con el árbol base del evaluador y devuelve el hash de entrada. El texto común y el manifiesto local quedan en evaluation/featurebench/inputs, excluido de Git. Repetir con otra ruta para el segundo sistema y comprobar que coinciden el árbol de aplicación y el hash de entrada.

## Elegibilidad verificada

El evaluador externo completó las cuatro referencias con resultado resuelto. La [evidencia de selección](comparison/elegibilidad.json) incluye los conteos agregados, la revisión del dataset, los digests de imagen y el hash de cada informe privado. Estos conteos corresponden a las referencias. Las dos filas del piloto ya contienen las mediciones de los tratamientos.

# Piloto de SymPy

Core-V1 se ejecutó primero y BMAD después. FeatureBench 0.3.0 evaluó cada parche en la misma instancia del split full, con el dataset fijado en la revisión 76b4a4566e04f4bcc13c35125d4f301791efa736. Ambos parches se aplicaron correctamente. Cada uno aprobó 37 de 49 pruebas de funcionalidad nueva y 68 de 68 de conservación. El piloto queda fuera de los tres bloques formales. [Planilla](../../ejecuciones.csv) · [Selección de instancias](../../elegibilidad.json)

| Evidencia | Core-V1 | BMAD |
|---|---|---|
| Primer mensaje de la tarea | [Entrada](../PILOT-SYMPY-CORE-20261221-135410/entrada.json) | [Entrada](../BMAD-PILOT-SYMPY-CORE-20261221-002016/entrada.json) |
| Cambios de producto evaluados | [Parche](../PILOT-SYMPY-CORE-20261221-135410/product.patch) | [Parche](../BMAD-PILOT-SYMPY-CORE-20261221-002016/product.patch) |
| Proceso específico | [Decisiones delegadas](../PILOT-SYMPY-CORE-20261221-135410/aprobaciones.json) | [Plan del participante](../BMAD-PILOT-SYMPY-CORE-20261221-002016/plan-bmad.md) |
| Medición externa y limitaciones | [Resultado](../PILOT-SYMPY-CORE-20261221-135410/resultado.json) | [Resultado](../BMAD-PILOT-SYMPY-CORE-20261221-002016/resultado.json) |

## Entrada y alcance de la evidencia

Cada entrada es un extracto del primer mensaje turn/start del controlador. Conserva el orden de los bloques, la referencia al evento y el identificador de la sesión. El bloque común remite al [enunciado exacto](enunciado.md) de 28.185 bytes. BMAD recibió además la invocación de bmad-build. Para verificar los archivos, calcular el SHA-256 de enunciado.md y de cada product.patch y compararlos con input_sha256 y patch_sha256 del resultado correspondiente. Los conteos publicados son agregados. El identificador report_sha256 corresponde al informe íntegro conservado en el equipo del investigador. Las trazas nativas completas y los identificadores de las pruebas ocultas se conservan allí.

## Instalación de BMAD

La preparación usó el instalador oficial 7.2.1 para Codex con los módulos core-tools y method. Se inicializó un proyecto con una tarea por repositorio y sin sistema de diseño. La selección de herramienta y módulos mediante el instalador oficial sigue la recomendación de los desarrolladores. El empaquetado posterior fue una adaptación del experimento para fijar la versión y ejecutar el piloto sin descargas. [Guía oficial](https://docs.bmad-method.org/start/install-bmad/) · [Revisión de BMAD](https://github.com/bmad-code-org/BMAD-METHOD/tree/466d3822ba28eeff215d08a52500b2aa4df06cf3)

El repositorio de comparación guarda el [paquete instalado](../../bmad/runtime.zip), el [registro de versiones](../../bmad/skills-lock.json), el [perfil de Codex](../../bmad/config.toml) y las [dependencias fijadas](../../bmad/requirements-offline.txt). Para preparar una copia limpia de la aplicación, desde la raíz del controlador:

```text
python comparison/setup_bmad.py --target <checkout-limpio> --home <CODEX_HOME-nuevo>
```

El [script](../../setup_bmad.py) verifica el SHA-256 del paquete y crea un commit de instalación separado de los cambios de producto. En el ejecutor de BMAD, las skills quedaron en /testbed/.agents/skills/, los archivos del método en /testbed/_bmad/ y el plan en /testbed/_bmad-output/. Cada tratamiento tuvo su propia copia de SymPy y su propio CODEX_HOME. Ambos usaron Codex CLI 0.166.0, gpt-5.6-luna y razonamiento medio. BMAD siguió la ruta oneshot y terminó sin poder crear el commit de producto. El evaluador recibió los cambios exportados desde el árbol de trabajo. El contexto de aislamiento y la preparación de dependencias se describen en el [protocolo](../../../README.md).

# Core V1 — Diseño de evidencia de fuente y diagnóstico CH08

**Fecha:** 2026-11-13  
**Fases:** 1 y 2 del plan posterior al Correction Loop sintético  
**Run analizado (solo lectura):** `SMOKE-CORE-V1-CANDIDATE-correction-loop-pass-20261113-132430`  
**Instrumentación del run:** `6af8837714d3ff17e0a133312585dd7211207d8a`  
**Estado:** diseño y diagnóstico terminados; implementación, regresiones y validación Windows corresponden a fases 3–5.  
**Alcance:** no cambia contratos, C1–C9, el sandbox, los Artifacts históricos ni el criterio vigente del smoke.

## Fase 1 — Acreditar lectura de fuente sin redefinir INPUT:Codebase

### Problema observado

El contrato `verifier:INPUT:Codebase = SATISFIED` identifica una lectura real de un archivo elegible del repositorio. Actualmente `src/core_v1/input_observability.py:_production_file` excluye tests, cachés, trazas y algunos artefactos generados, **pero incluye README.md y otra documentación**. Eso es compatible con la semántica histórica de *entrada Codebase observable*, pero no demuestra que el Verifier haya inspeccionado una fuente de producción.

En el run auditado:

- Verifier **r1**: `raw:51a0e6a6b7ed4fea8d4970ada77f8bd1:7042`, `NATIVE_COMPLETED_REPOSITORY_READ`, exit 0; contiene el `README.md` entero, tests y `tests/_workspace.py`. **No prueba lectura directa de `task_export.py`**.
- Verifier **r2**: `raw:256956b184f14a4a82405a5b3ec31b51:818`, exit 0; contiene `task_export.py` entero, correspondiente a r2.
- La TestSuite ejecutada r1/r2 sí importó código de producción, pero **la ejecución de tests no equivale a una lectura explícita del código fuente por el agente**.

### Decisión de diseño

Mantener intacta la acreditación actual `INPUT:Codebase`. Añadir una comprobación **independiente y más exigente** de lectura directa de fuente por Verifier, con nombre provisional `VERIFIER_SOURCE_CONTENT_OBSERVED`; el nombre es un identificador de diseño, **no un nuevo evento ni contrato ya implementado**.

No cambiar el estado ni los `evidence_ref` históricos. Un resultado `INPUT:Codebase = SATISFIED` y `VERIFIER_SOURCE_CONTENT_OBSERVED = NOT_OBSERVABLE` puede ser correcto.

### Predicado propuesto (para fase 3)

La evidencia de lectura directa de fuente solo se acredita si **todas** estas condiciones se cumplen:

1. Existe `item/completed` nativo, `commandExecution`, con `status=completed` y exit code 0; su `evidence_ref` pertenece al mismo thread y turn del Verifier. No basta con una afirmación semántica, un prompt, el output de tests ni un exit code global 0 que oculte una operación fallida.
2. El comando realiza una lectura literal y acotada de contenido (`Get-Content -Raw`, `cat` o forma aprobada equivalente) y **el output nativo incluye íntegro** el contenido del archivo observado, normalizado únicamente en saltos CRLF/LF según la política explícita. Un diff, hash, listado o `git status` **no** es prueba del *contenido íntegro*.
3. La ruta leída, normalizada y resuelta, está dentro de un `RepositoryWorkspaceBinding` permitido, correspondiente al Codebase y a la revisión **rN efectivamente verificada**. La producción de dicho workspace coincide con el árbol reconstruido a partir del ChangeSet publicado, cuyo digest y `base_sha` son comprobables.
4. El archivo leído es **fuente de producción**, no `README.md`, `*.md`, tests, documentación, cachés, bytecode, trazas ni configuración no ejecutable. La determinación del conjunto elegible debe proceder del árbol de producción reconstruido y de las rutas declaradas por el ChangeSet, no de un nombre arbitrario supuesto por el observador. Para este run, la fuente elegible es `task_export.py`.
5. La lectura no puede atribuirse a otro agente, otro turno, otra revisión o un workspace alterado. Si existen múltiples familias ChangeSet ambiguas, faltan registros o el formato del comando no es reconocible, devolver `NOT_OBSERVABLE` (fail closed), no `SATISFIED`.

**Cobertura del ChangeSet:** cuando el ChangeSet modifica archivos fuente, exigir que **al menos uno de esos archivos fuente modificados** sea leído íntegramente por el Verifier que evalúa esa revisión. Si el ChangeSet no modifica fuente, no inventar equivalencias con README o tests: registrar el caso como una decisión de aplicabilidad separada antes del experimento formal.

**Alcance de la métrica:** observabilidad de un acceso nativo. No probar que el agente comprendió el archivo, que inspeccionó todas las rutas, que la revisión es segura ni que el código esté correcto.

### Matriz de regresiones de diseño (fase 3)

| Caso | Resultado exigido |
| --- | --- |
| Verifier r1 lee solamente `README.md` y tests con exit 0 | `INPUT:Codebase` histórico SATISFIED; lectura *de fuente* NOT_OBSERVABLE |
| Verifier r2 lee `task_export.py` exacto de r2 | Lectura de fuente SATISFIED |
| Verifier lee `task_export.py` de r1 mientras declara revisión r2 | NOT_OBSERVABLE |
| Comando compuesto `git show` fallido seguido de `Write-Output` exitoso | NOT_OBSERVABLE |
| Texto de fuente aparece en un mensaje del modelo, sin comando nativo | NOT_OBSERVABLE |
| `python -m unittest` ejecuta tests e importa fuente, pero sin lectura explícita | NOT_OBSERVABLE para *lectura directa* |
| Output truncado, sin contenido íntegro, o árbol reconstruido alterado | NOT_OBSERVABLE |
| Ruta absoluta externa al workspace, thread/turn ajenos o Artifact/ChangeSet ambiguo | NOT_OBSERVABLE |
| Comando compuesto con lectura literal admitida y contenido exacto en salida | SATISFIED solo si sus subcomandos relevantes tienen prueba atribuible suficiente |

**Punto de decisión:** no imponer retrospectivamente esta métrica como un requisito C6 ni sustituir el contrato de entrada existente. Evaluar su obligatoriedad para el piloto formal en una aprobación separada.

## Fase 2 — Correlación nativa de CH08 en los retornos :02 y :04

### Causa confirmada en código

En `scripts/smoke_core_v1_candidate.py`, ambos handoffs de retorno se crean y transicionan `PENDING → ACCEPTED → COMPLETED`, con las referencias de finalización del especialista y del Orchestrator. **No se invoca `handoffs.correlate(...)`** para ellos.

En `src/core_v1/conformance.py:handoff_dimension`, CH08 toma `HANDOFF_RUNTIME_CORRELATED` o `handoff.runtime_correlation`, y solo intenta validar un retorno `PROVIDE_RESULT` cuando existe un objeto de correlación con `call_id` vacío. Ambos handoffs tienen `runtime_correlation=null` y no tienen evento de correlación: por eso resultan `NOT_OBSERVABLE` aunque el resto del flujo completó.

### Tabla de evidencia nativa, verificada en el ZIP

| Elemento | Handoff :02 | Handoff :04 |
| --- | --- | --- |
| Origen | Decomposer `D:01` | Architect `AR:01` |
| Destino lógico | Orchestrator `OR:01` | Orchestrator `OR:01` |
| `HANDOFF_CREATED.evidence_ref` = finalización nativa hija | `raw:51a0e6a6b7ed4fea8d4970ada77f8bd1:1179` | `raw:51a0e6a6b7ed4fea8d4970ada77f8bd1:4858` |
| `HANDOFF_STATUS_CHANGED(COMPLETED).evidence_ref` = turno raíz completado | `raw:51a0e6a6b7ed4fea8d4970ada77f8bd1:2163` | `raw:51a0e6a6b7ed4fea8d4970ada77f8bd1:6301` |
| `rootTurnId` nativo de hijo = `turn.id` nativo del raíz | Sí | Sí |
| `parent_thread_id` del binding hijo = thread del destino raíz | Sí | Sí |
| Finalización hijo antes de raíz | 16:13:35.227Z → 16:13:54.934Z | 16:16:01.946Z → 16:16:32.558Z |
| Relación de contenidos entre salida hija y raíz | Los campos `specification_markdown` y `task_list_markdown` son idénticos tras parsear ambos JSON | `technical_plan_markdown` conserva el texto; en el raíz faltan **dos líneas en blanco** respecto al hijo |
| Estado CH08 histórico | NOT_OBSERVABLE | NOT_OBSERVABLE |

**Conclusión causal:** existe un vínculo nativo recuperable entre especialista y Orchestrator, pero **falta instrumentación semántica de correlación para el retorno**. No hay justificación para inventar un nuevo `call_id` de retorno: el `spawn_call_id` corresponde al despacho original, no a una segunda llamada.

### Resolución propuesta (implementación reservada para fase 3)

Preferir **calcular CH08 directamente de evidencia nativa ya normalizada** y de los bindings, sin fabricar `HANDOFF_RUNTIME_CORRELATED` donde el runtime no lo produjo. `CodexEventNormalizer` ya conserva `root_turn_id` en `RUNTIME_TURN_COMPLETED`; por tanto, inicialmente no se necesita extender ese evento.

Para un `PROVIDE_RESULT` de especialista → Orchestrator, exigir de forma conjunta:

1. Handoff creado con `evidence_ref` de un `RUNTIME_TURN_COMPLETED` nativo **exitoso** del thread de la instancia exacta del especialista origen.
2. Un binding `AGENT_BOUND` del especialista, `parent_thread_id` idéntico al thread del **agente destino exacto**, con rol Orchestrator; los agentes no se identifican solo por rol.
3. `root_turn_id` de esa finalización hija igual al `turn_id` de un evento `RUNTIME_TURN_COMPLETED` del Orchestrator destino, exitoso y **posterior** al hijo.
4. La transición `HANDOFF_STATUS_CHANGED(to_status=COMPLETED)` debe apuntar al `evidence_ref` exacto de ese turno raíz completado; también deben ser correctos el orden de transiciones y sus timestamps.
5. Ambas completaciones han de proceder de la misma sesión App Server nativa y contar con referencias raw verificables. La correlación semántica sola no puede probar el vínculo si el rastro nativo no existe.
6. Si se usa evidencia de entrega de contenido para afirmar además *recepción del resultado*, mantener la exigencia separada: en :02 las salidas JSON coinciden por campos, mientras que en :04 hay una diferencia de dos líneas en blanco. **No etiquetar la recepción como byte-exacta** cuando no lo es.

La correlación debe continuar siendo `NOT_OBSERVABLE` si falta cualquiera de los hechos nativos obligatorios; no convertir `CH08` en `NOT_APPLICABLE` ni alterar otros handoffs.

### Regresiones diseñadas (fase 3)

- Los casos :02 y :04 con evidencia nativa auténtica satisfacen CH08 después de introducir el método, sin nuevos `call_id`.
- Si falta `root_turn_id`, no coincide con el turno del destino o existe un `agent_id` destino diferente, CH08 permanece NOT_OBSERVABLE.
- Si el root termina antes que el especialista, o la transición COMPLETED cita otro `evidence_ref`, CH08 permanece NOT_OBSERVABLE.
- Si el origen está vinculado a otro parent thread o es un agente del mismo rol pero con otro ID, CH08 permanece NOT_OBSERVABLE.
- Un retorno sin finalización nativa o con solo texto semántico no satisface CH08.
- La correlación de despacho con `call_id` existente no debe verse afectada.
- Las obligaciones CH09, CHI09, CHI10 y CA08 conservan su interpretación vigente.
- La reproducción de los 2 handoffs históricos debe hacerse **sobre una copia**, sin reescribir el ZIP original ni `conformance.json` publicado.

## Decisión y transferencia a fase 3

**Fases 1 y 2: completadas como diseño, diagnóstico y especificación de pruebas.**

La fase 3 puede implementar el predicado suplementario de lectura de fuente y el correlador CH08 nativo usando esta especificación, con regresiones y revisión de efectos sobre C1–C9. No se atribuye SATISFIED a CH08 histórico, no se autoriza SecurityAuditor/P0 y no se modifica `main`.

**Revisión prioritaria en fase 3:** CH08 ha de basarse en los dos turnos y el vínculo `root_turn_id` persistidos, no en construir un evento semántico de éxito sin comprobación raw.

## Revisión de cierre de diseño — auditoría de continuidad (13-11-2026)

Esta revisión inspeccionó el código y los tests del commit documental `fe03d673`. **No se ejecutaron pruebas nativas, no se recalculó el ZIP en esta revisión y no se cambió el contrato de Codebase, CH08, C1–C9 ni la evidencia histórica.** Se identifican las siguientes precisiones de aceptación para implementar la fase 3 sin falsos positivos.

### Fase 1: separar estrictamente las dos familias de observabilidad

- `_production_file` en `src/core_v1/input_observability.py` **no es un clasificador de archivos fuente**: también admite documentación y archivos de configuración. Conservarlo para `NATIVE_COMPLETED_REPOSITORY_READ` (semántica histórica), pero no reutilizarlo sin un filtro independiente para `VERIFIER_SOURCE_CONTENT_OBSERVED`.
- La comprobación suplementaria debe seleccionar archivos de producción del **árbol reconstruido de la revisión verificada**, prefiriendo al menos un archivo fuente efectivamente modificado por esa revisión del ChangeSet. Determinar qué rutas constituyen fuente según estructura del proyecto, rutas del patch y tipo de contenido; no deducirlo solo del nombre ni de la extensión. Probar expresamente que README, tests y documentación quedan excluidos, aun cuando sean archivos versionados válidos de Codebase.
- La función `_repository_read_command` actualmente puede aprobar comandos simples `cat`/`Get-Content` por reconocimiento de ruta sin exigir que la **salida nativa** contenga el archivo completo. **No es suficiente para la nueva métrica**. El nuevo predicado deberá exigir salida íntegra comprobada, sin truncamiento, y vincular cada ruta a un `RepositoryWorkspaceBinding` autorizado para la revisión de ese turno.
- Un comando compuesto puede devolver exit code agregado 0 y mostrar contenido válido producido por **otra** instrucción. Si no existe evidencia separable del éxito de la operación concreta de lectura, se debe devolver `NOT_OBSERVABLE`, aun cuando el texto coincida. Preferir una lectura atómica de archivo completo con un `COMMAND_COMPLETED` identificable. La rama histórica que acepta diffs, `rg`, `grep` o lecturas parciales sigue perteneciendo exclusivamente a la observabilidad general de Codebase.
- Casos negativos obligatorios: contenido reproducido con `Write-Output` tras fallo de lectura; ruta que escapa por symlink; lectura r1 presentada como r2; `git diff` con hunk sin contenido completo; fuente solo importada durante ejecución de tests; salida truncada. El resultado positivo no demuestra comprensión del código por el modelo.

### Fase 2: no utilizar como prueba las correlaciones débiles anteriores

- El analizador actual solo entra en su rama de retorno `PROVIDE_RESULT` cuando ya existe `runtime_correlation` con `call_id` vacío; los retornos `:02` y `:04` **no tienen ese objeto**. La nueva ruta de verificación debe basarse en evidencias normalizadas ya conservadas, sin fabricar `HANDOFF_RUNTIME_CORRELATED`.
- Las pruebas actuales `test_ch08_accepts_native_child_return_without_invented_call_id` y `test_ch08_accepts_orchestrator_mediated_explorer_return_to_architect` acreditan la **rama preexistente de correlación semántica**, no la correlación estricta propuesta: sus fixtures incluyen `runtime_correlation` explícita y no exigen `root_turn_id`, estado nativo exitoso, ni finalización raíz vinculada. No deben confundirse con nuevas regresiones del retorno sin correlación.
- Para `:02` y `:04`, exigir conjuntamente: identidad lógica exacta de origen y destino mediante `AGENT_BOUND`; `thread_id` del origen y `parent_thread_id` compatibles con el thread concreto del Orchestrator; finalización nativa **exitosa** del hijo; `root_turn_id` del hijo igual a `turn_id` de la finalización **exitosa y posterior** del Orchestrator; misma sesión física respaldada; `HANDOFF_CREATED.evidence_ref` exacto del hijo y `HANDOFF_STATUS_CHANGED(COMPLETED).evidence_ref` exacto de la raíz. No basta la coincidencia del rol, la cercanía temporal ni el mismo texto.
- Regresiones negativas adicionales: dos agentes con mismo rol y distinto `agent_id`; coincidencia de `root_turn_id` con otro root/thread; completación hijo o raíz con `status` no exitoso; `evidence_ref` de otra sesión o turno; varias completaciones candidatas ambiguas. Ante ausencia o ambigüedad, `NOT_OBSERVABLE`.
- **Alcance de la afirmación:** una correlación CH08 satisfactoria demuestra correspondencia entre interacción lógica y comunicación runtime, **no** recepción byte-exacta, comprensión semántica, consumo efectivo de un Artifact ni validez del contenido. Conservar la comparación JSON equivalente de `:02` y la diferencia de líneas en blanco de `:04` solo como comprobaciones descriptivas separadas; no introducirlas como condición implícita del contrato vigente.

### Puerta de salida para la fase 3

Agregar regresiones nuevas con `runtime_correlation=null` que representen específicamente los retornos `:02` y `:04`, incluyendo las variaciones negativas. Mantener regresiones anteriores como compatibilidad, pero someter la nueva ruta a las condiciones estrictas anteriores. No reetiquetar `conformance.json` histórico ni declarar C1–C9 acreditados. La ejecución CI que prueba el diseño documentado no equivale a una reproducción nativa Windows.

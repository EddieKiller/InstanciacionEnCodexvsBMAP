# D26 — Publicación nativa dirigida por Orchestrator, sin MCP

**Fecha:** 2026-11-18. **Estado:** variante exploratoria implementada en instrucciones; **NO validada en Codex live**, ni habilitada para P0.
**Rama:** `feature/codex_home_native_publication`, derivada directamente de `feature/codex_home` a `85a5adf43cf1d24ee5f9d89d3a1ea30be3f4f9a9`.
**Alternativa aislada:** D25 MCP permanece en `feature/codex_home_publication`, sin merge.

## Objetivo y elección PSM

Recuperar la sencillez del prototipo `codex-framework-v1`: Decomposer produce contenidos lógicos y Orchestrator los escribe mediante herramientas nativas de Codex y anexa directamente los eventos y metadatos de publicación.

**No se usa MCP ni se exige invocar `ArtifactRegistry`, `HandoffRecorder` o `GateRecorder` para estas publicaciones observacionales.** Las clases permanecen en el repositorio para otros caminos/experimentos; eliminarlas rompería infraestructura existente. El cambio ocurre en el *mecanismo PSM de publicación* y en instrucciones de agentes, no en PIM, D14, serialización v3 ni estados.

La ruta de evidencia previa a esta variante mantiene:
- `artifacts.jsonl` para los registros físicos/lógicos de Artifact.
- `framework-events.jsonl` para `HANDOFF_CREATED`, `HANDOFF_STATUS_CHANGED`, `ARTIFACT_PUBLISHED`, `GATE_REQUESTED` y correlaciones soportadas.
- `raw-appserver-events.jsonl` como captura primaria del App Server.

**No añadir `events.jsonl`**: duplicaría D13. Los eventos manuales se serializan con los nombres y envoltorios fijados en los esquemas PSM v3, no con los formatos antiguos abreviados del prototipo.

## Procedimiento nativo de S01

1. `CODEX_HOME` aislado provee en el AGENTS.md generado la identidad del run y rutas absolutas de almacenamiento. Se instalan snapshots de los esquemas operacionales de Artifact, Handoff, Gate y FrameworkEvent.
2. La configuración aislada solicita `[sandbox_workspace_write].writable_roots = [<absolute-run-dir>]`. El checkout objetivo sigue siendo `cwd`. La configuración fuente versionada no se altera.
3. Orchestrator declara Handoff DELEGATE_TASK PENDING con evento append-only y delega nativamente al especialista incluyendo toda la intención funcional.
4. Decomposer devuelve Specification y TaskList completas y diferenciadas. Orchestrator espera un resultado terminal auténtico.
5. Orchestrator escribe dos archivos UTF-8, comprueba bytes y SHA-256, decide revisión, anexa los ArtifactRecords y eventos ARTIFACT_PUBLISHED. La identidad lógica es Decomposer; el escritor físico es Orchestrator.
6. Declara el PROVIDE_RESULT con ArtifactRefs registrados y transiciones respaldadas; después solicita `GATE_REQUESTED` S01 PENDING con ambos ArtifactRefs.
7. Espera decisión humana: no avanza a Architect/Implementer ni infiere APPROVED.

Si no hay capacidad efectiva de leer/escribir o una operación de publicación falla, **se detiene el flujo**; no se repara retroactivamente con Python ni se inventa evidencia.

## Distinciones y límites de verificación

- **Responsabilidad y decisión:** Orchestrator determina qué declarar, qué publicar y cuándo. Python provee sólo transporte/bootstrap y la observación pasiva del App Server.
- **Escritura física:** una referencia JSONL no demuestra que un Artifact exista. El smoke deberá leer el archivo y validar el digest de los bytes efectivamente persistidos.
- **Evento semántico:** escribir `HANDOFF_CREATED` no prueba por sí solo que `spawn_agent` haya ocurrido. Una traza del App Server debe corroborarlo antes de emitir un dictamen D22.
- **Control de acceso:** `writable_roots` es solicitud de configuración, **no garantía de sandbox efectivo**. En los smokes D23/D25 el runtime reportó `readOnly` pese a `workspace-write`; este problema no está resuelto por instrucciones.
- **Integridad de captura:** habilitar escritura sobre todo el directorio del run también expone potencialmente archivos del observador, incluido `raw-appserver-events.jsonl`. Las instrucciones dicen no tocarlos, pero eso **no constituye aislamiento técnico**. En consecuencia, esta variante es válida sólo como **experimento exploratorio** hasta separar por controles del sistema las escrituras de agentes de la evidencia primaria, o demostrar que existe protección efectiva equivalente. No declarar la captura inmutable sin corroboración externa.
- **Concurrencia y duplicación:** el JSONL manual no tiene las garantías de consistencia del registro programático. Es necesario auditar IDs únicos, transiciones, referencias, orden de eventos y revisiones; sólo hay un escritor semántico previsto (Orchestrator).
- **Alcance:** primer S01 con Decomposer. No se implementa reanudación S01, proceso completo, P0/E1–E3 ni nuevas reglas del PIM.

## Pruebas necesarias

1. CI unitaria completa y `compileall`; comprobar `CODEX_HOME` generado, ausencia de MCP y writable root específico del run.
2. Preflight real de lectura del checkout y escritura nativa de prueba en la ruta del run. Examinar política efectiva de `thread/start` / `turn/start`.
3. Smoke independiente con tarea de normalización de usuario, solo intención funcional y base Git verificada; no mencionar roles ni Gates en el prompt.
4. Confrontar archivos, ArtifactRecords y eventos semánticos con `raw-appserver-events.jsonl`, distinguiendo declaración frente a evidencia observada y auditando D22 por obligación.
5. En caso de fallo, preservar las trazas y evaluar el bloqueo como tal, sin datos inferidos ni scripts de reparación post hoc.

La variante D25 MCP y el P0 formal permanecen intactos.

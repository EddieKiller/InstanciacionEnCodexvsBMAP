# Serialización operacional Core-V1 — frozen v3

## 1. Principios

Estas estructuras son representaciones PSM serializables de conceptos PIM ya definidos. No agregan clases al PIM.

Se adoptan las siguientes reglas:

- el formato lógico de intercambio/persistencia será JSON/JSONL;
- `Context` es opcional dentro de `Handoff`;
- cuando `Context` existe, `summary` debe existir;
- `Artifact` siempre se referencia mediante `(artifact_id, revision)`;
- un Handoff puede incluir Artifacts directamente y/o referenciarlos como `ContextSource`;
- las referencias físicas no se duplican en cada `ContextSource`: se resuelven mediante el registro de Artifacts;
- los campos `runtime_correlation` no alteran la semántica del Handoff; sólo enlazan el objeto lógico con Codex;
- los timestamps y cambios de estado se preservan mediante eventos append-only; los objetos representan el estado lógico y los eventos representan su evolución.

---

# 2. Artifact

## 2.1. Estructura

```json
{
  "artifact_id": "A:ChangeSet:F003",
  "artifact_type": "ChangeSet",
  "revision": 2,
  "ref": ".framework/runs/R017/artifacts/changeset-r2.patch",
  "digest": "sha256:...",
  "logical_producer_agent_id": "A-R017-IM-02",
  "logical_producer_role": "implementer"
}
```

## 2.2. Campos

| Campo | Requerido | Semántica |
|---|---:|---|
| `artifact_id` | sí | Identidad lógica estable del Artifact a través de sus revisiones |
| `artifact_type` | sí | Uno de los `ArtifactSubtype` definidos por Core-V1 |
| `revision` | sí | Revisión lógica publicada, entero >= 1 |
| `ref` | sí | Referencia física resoluble: path, anchor, Git ref, patch, etc. |
| `digest` | sí | Huella del contenido/estado publicado |
| `logical_producer_agent_id` | condicional | Agent lógico que produjo esa revisión; `null` únicamente para Artifacts externos no producidos por un Agent del Run |
| `logical_producer_role` | condicional | RoleProfile activo del productor; `null` únicamente para Artifacts externos no producidos por un RoleProfile del Run |

## 2.3. Artifact externo: Codebase

En Core-V1, `Codebase` representa la base externa e inmutable del Run:

```text
Codebase = (repository, baseSHA)
```

Se registra al inicializar el Run como un `Artifact` de revisión 1, pero no se atribuye artificialmente a ningún Agent o RoleProfile:

```json
{
  "artifact_id": "A:Codebase:R017",
  "artifact_type": "Codebase",
  "revision": 1,
  "ref": "git:OWNER/REPOSITORY@BASE_SHA",
  "digest": "sha256:...",
  "logical_producer_agent_id": null,
  "logical_producer_role": null
}
```

La ausencia de productor lógico sólo es válida para este tipo de entrada externa. Los Artifacts producidos durante el Run mantienen `logical_producer_agent_id` y `logical_producer_role` obligatorios.

El `Codebase` no incrementa su revisión cuando el Implementer modifica archivos. Las candidatas se representan separadamente mediante:

```text
CandidateState_r = Codebase + ChangeSet_r
```

Por tanto, el mismo `Codebase r1` puede ser consumido por varios RoleProfiles y su uso se registra independientemente del mecanismo por el cual quedó disponible.

---

## 2.4. Regla de identidad

```text
artifact_id igual + digest igual
→ misma revisión lógica

artifact_id igual + digest diferente + republicación explícita
→ revision + 1
```

Un cambio de archivo observado no incrementa por sí mismo `revision`.

## 2.5. Serialización específica de TestSuite

`TestSuite` es un Artifact lógico producido por Verifier y distinto de `Codebase`.

Una representación física recomendada es un manifest versionado:

```json
{
  "artifact_id": "A:TestSuite:F003",
  "artifact_type": "TestSuite",
  "revision": 2,
  "candidate_change_set": {
    "artifact_id": "A:ChangeSet:F003",
    "artifact_type": "ChangeSet",
    "revision": 3
  },
  "entries": [
    {
      "kind": "SELECTED_EXISTING",
      "ref": "tests/test_existing.py",
      "digest": "sha256:..."
    },
    {
      "kind": "VERIFIER_CREATED",
      "ref": ".framework/runs/R017/verification/tests/test_edge_case.py",
      "digest": "sha256:..."
    }
  ]
}
```

`entries.kind` puede expresar, como mínimo:

```text
SELECTED_EXISTING
VERIFIER_CREATED
VERIFIER_MODIFIED
```

La referencia lógica no exige que todos los archivos estén físicamente fuera del repositorio. Una prueba existente puede residir dentro del Codebase y ser seleccionada como miembro de TestSuite sin cambiar su productor original.

Las pruebas creadas o modificadas por Verifier deben persistirse de modo que no contaminen el `ChangeSet` reconstruible del Implementer.

La misma revisión de TestSuite puede asociarse a más de una revisión de ChangeSet cuando la suite no cambia materialmente. Una nueva ejecución genera evidencia en `ExecutionTrace`, no una revisión automática de TestSuite.

---

# 3. ArtifactRef

Los Handoffs, Contexts y Gates no duplican el Artifact completo. Usan una referencia mínima:

```json
{
  "artifact_id": "A:TechnicalPlan:F003",
  "artifact_type": "TechnicalPlan",
  "revision": 2
}
```

Campos:

| Campo | Requerido |
|---|---:|
| `artifact_id` | sí |
| `artifact_type` | sí |
| `revision` | sí |

`ref`, `digest` y productor se resuelven en el ArtifactRegistry.

---

# 4. Context

## 4.1. Estructura

```json
{
  "context_id": "CTX:H017",
  "summary": "Explorar únicamente los componentes relacionados con autenticación para F003.",
  "source_refs": [
    {
      "source_kind": "Artifact",
      "source_id": "A:Codebase:F003",
      "revision": 1
    },
    {
      "source_kind": "Artifact",
      "source_id": "A:Specification:F003",
      "revision": 1
    }
  ]
}
```

## 4.2. Campos

| Campo | Requerido | Semántica |
|---|---:|---|
| `context_id` | sí | Identidad del Context asociado a la interacción |
| `summary` | sí si existe Context | Síntesis de la información activa relevante |
| `source_refs` | sí | Lista, posiblemente vacía, de ContextSource seleccionados |

## 4.3. ContextSourceRef

```json
{
  "source_kind": "Artifact",
  "source_id": "A:Specification:F003",
  "revision": 1
}
```

`source_kind` puede ser:

```text
Artifact
SemanticMemory
EpisodicMemory
```

Para Core-V1, los `source_refs` serán normalmente `Artifact`.

Regla:

- `revision` es requerida cuando `source_kind = Artifact`;
- para `SemanticMemory` o `EpisodicMemory`, Core-V1 no define aún un mecanismo persistente y, por tanto, esas variantes permanecen reservadas para futuras instanciaciones.

La selección de `summary` y `source_refs` corresponde semánticamente al Agent productor del Handoff. `make_context(...)` sólo estructura/valida.

---

# 5. Handoff

## 5.1. Estructura

```json
{
  "handoff_id": "H017",
  "source": {
    "agent_id": "A-R017-AR-01",
    "role": "architect"
  },
  "target": {
    "agent_id": null,
    "role": "explorer"
  },
  "intent": "REQUEST_INFO",
  "purpose": "Obtener evidencia dirigida sobre el subsistema de autenticación.",
  "status": "PENDING",
  "artifact_refs": [
    {
      "artifact_id": "A:Codebase:F003",
      "artifact_type": "Codebase",
      "revision": 1
    }
  ],
  "context": {
    "context_id": "CTX:H017",
    "summary": "Explorar sólo el alcance relevante para F003.",
    "source_refs": [
      {
        "source_kind": "Artifact",
        "source_id": "A:Codebase:F003",
        "revision": 1
      },
      {
        "source_kind": "Artifact",
        "source_id": "A:Specification:F003",
        "revision": 1
      }
    ]
  },
  "runtime_correlation": {
    "call_id": null,
    "sender_thread_id": null,
    "receiver_thread_id": null
  }
}
```

## 5.2. Campos

| Campo | Requerido | Semántica |
|---|---:|---|
| `handoff_id` | sí | Identidad única de la interacción semántica |
| `source.agent_id` | sí para el emisor ya existente | Agent lógico productor |
| `source.role` | sí | RoleProfile del productor lógico |
| `target.agent_id` | no al crear el Handoff | Puede ser desconocido antes de crear/bindear el subagent |
| `target.role` | sí | RoleProfile consumidor esperado |
| `intent` | sí | `DELEGATE_TASK`, `PROVIDE_RESULT`, `PROVIDE_FEEDBACK` o `REQUEST_INFO` |
| `purpose` | sí | Para qué se realiza la interacción |
| `status` | sí | `PENDING`, `ACCEPTED`, `REJECTED`, `COMPLETED`, `FAILED` |
| `artifact_refs` | sí | Lista, posiblemente vacía, de Artifacts incluidos directamente |
| `context` | no | `0..1 Context`, conforme al PIM |
| `runtime_correlation` | no inicialmente | Evidencia que enlaza la interacción lógica con Codex |

## 5.3. RuntimeCorrelation

```json
{
  "call_id": "call_81",
  "sender_thread_id": "thr_root",
  "receiver_thread_id": "thr_42"
}
```

Estos campos se completan cuando la evidencia runtime está disponible.

`physicalDispatcher` no se agrega al Handoff lógico. Si Orchestrator despacha físicamente una interacción cuyo `source.role` lógico es Architect, esa diferencia se demuestra mediante la correlación runtime y el ThreadBindingRegistry.

---

# 6. Gate

## 6.1. Estado lógico

```json
{
  "gate_id": "S07/S08",
  "purpose": "Decidir el cierre de la candidata después de la auditoría de seguridad.",
  "status": "PENDING",
  "feedback": null,
  "requested_by": {
    "agent_id": "A-R017-OR-01",
    "role": "orchestrator"
  },
  "decided_by_human_actor_id": null,
  "reviewed_artifact_refs": [
    {
      "artifact_id": "A:SecurityReport:F003",
      "artifact_type": "SecurityReport",
      "revision": 1
    },
    {
      "artifact_id": "A:ChangeSet:F003",
      "artifact_type": "ChangeSet",
      "revision": 2
    },
    {
      "artifact_id": "A:ExecutionTrace:R017",
      "artifact_type": "ExecutionTrace",
      "revision": 2
    }
  ]
}
```

## 6.2. Campos

| Campo | Requerido | Semántica |
|---|---:|---|
| `gate_id` | sí | Identidad del Gate (`S01`, `S02`, `S07/S08`) |
| `purpose` | sí | Finalidad de la decisión humana |
| `status` | sí | `PENDING`, `APPROVED`, `REJECTED` |
| `feedback` | no | Último feedback humano relevante mientras `PENDING` o asociado a la decisión |
| `requested_by.agent_id` | sí | Agent Orchestrator que materializa la solicitud |
| `requested_by.role` | sí | `orchestrator` |
| `decided_by_human_actor_id` | requerido al decidir | HumanActor que emite `APPROVED` o `REJECTED` |
| `reviewed_artifact_refs` | sí | Revisiones exactas sometidas a decisión |

## 6.3. Evolución append-only

El objeto Gate representa el estado lógico actual. La historia no debe reconstruirse sobrescribiendo el objeto.

Se preserva mediante eventos:

```json
{
  "event": "GATE_REQUESTED",
  "gate_id": "S07/S08",
  "reviewed_artifact_refs": [
    {"artifact_id": "A:SecurityReport:F003", "artifact_type": "SecurityReport", "revision": 1},
    {"artifact_id": "A:ChangeSet:F003", "artifact_type": "ChangeSet", "revision": 2},
    {"artifact_id": "A:ExecutionTrace:R017", "artifact_type": "ExecutionTrace", "revision": 2}
  ]
}
```

Si HumanActor solicita cambios, el Gate sigue `PENDING`:

```json
{
  "event": "GATE_REVIEW_UPDATED",
  "gate_id": "S07/S08",
  "feedback": "Mitigar F-02 y F-04 antes de aprobar.",
  "reviewed_artifact_refs": [
    {"artifact_id": "A:SecurityReport:F003", "artifact_type": "SecurityReport", "revision": 2},
    {"artifact_id": "A:ChangeSet:F003", "artifact_type": "ChangeSet", "revision": 3},
    {"artifact_id": "A:ExecutionTrace:R017", "artifact_type": "ExecutionTrace", "revision": 3}
  ]
}
```

La decisión final:

```json
{
  "event": "GATE_DECIDED",
  "gate_id": "S07/S08",
  "status": "APPROVED",
  "human_actor_id": "TEAM",
  "reviewed_artifact_refs": [
    {"artifact_id": "A:SecurityReport:F003", "artifact_type": "SecurityReport", "revision": 2},
    {"artifact_id": "A:ChangeSet:F003", "artifact_type": "ChangeSet", "revision": 3},
    {"artifact_id": "A:ExecutionTrace:R017", "artifact_type": "ExecutionTrace", "revision": 3}
  ]
}
```

La decisión siempre queda vinculada a revisiones exactas.

---

# 7. Relaciones preservadas

La serialización no elimina ninguna de las dos rutas PIM de Artifact:

```text
Handoff → Artifact
```

y:

```text
Handoff → Context → ContextSource ← Artifact
```

Por tanto:

- `artifact_refs` materializa la relación directa;
- `context.source_refs` materializa la relación contextual;
- no se exige que un Artifact aparezca simultáneamente en ambas.

---

# 8. Qué no se serializa como objeto de dominio adicional

No se introducen objetos nuevos para:

- `ContextBuilder`;
- `GateAdapter`;
- `Tool`;
- `Skill`;
- `physicalDispatcher`.

`Skill` y tools son bindings PSM/configuración. `physicalDispatcher` es evidencia runtime. `ContextBuilder` y `GateAdapter` no existen como componentes autónomos en Core-V1.

---

# 9. Persistencia prevista

Sin construir aún el repositorio, la futura persistencia lógica queda conceptualmente así:

```text
artifacts.jsonl
    Artifact publications

framework-events.jsonl
    Handoff lifecycle
    Gate lifecycle
    runtime-normalized evidence
    semantic framework events

raw-appserver-events.jsonl
    mensajes App Server sin alterar
```

`Context` se serializa dentro del Handoff y no necesita un archivo propio.
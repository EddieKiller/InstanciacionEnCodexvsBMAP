# Obligaciones de conformidad del proceso — Core-V1
## Versión v8 — aclaración normativa de revisión humana y cierre seguro (CV05)

Esta revisión conserva las cinco dimensiones, los IDs de obligaciones y la
semántica de independencia de Verifier de v7. Aclara exclusivamente cuándo
un riesgo crítico reportado constituye una violación del proceso de cierre.
La v7 permanece disponible como antecedente histórico; v8 rige antes de P0.

## 1. Propósito y alcance

Este documento define las obligaciones propuestas para evaluar la conformidad entre el proceso ejecutado por una instanciación PSM y el proceso definido por el PIM Core-V1.

La evaluación se organiza en cinco dimensiones:

\[
\mathbf{C}(r)=
\left(
C_{stage},
C_{handoff},
C_{artifact},
C_{gate},
C_{contract}
\right)
\]

La definición de estas dimensiones busca evitar solapamientos:

| Dimensión | Pregunta principal |
|---|---|
| \(C_{stage}\) | ¿Las actividades ocurrieron en el orden y trayectoria permitidos? |
| \(C_{handoff}\) | ¿Las interacciones interagente ocurrieron con la semántica definida? |
| \(C_{artifact}\) | ¿Los productos de trabajo existen y mantienen identidad, revisión y trazabilidad coherentes? |
| \(C_{gate}\) | ¿Los puntos de decisión humana fueron solicitados, decididos y respetados correctamente? |
| \(C_{contract}\) | ¿Los ArtifactSubtype consumidos y producidos están permitidos por el IOContract del RoleProfile? |

### 1.1. Estados de evaluación

Cada obligación aplicable a un run se clasifica como:

- `SATISFIED`: existe evidencia suficiente de cumplimiento.
- `VIOLATED`: existe evidencia suficiente de incumplimiento.
- `NOT_OBSERVABLE`: la obligación era aplicable, pero la evidencia disponible no permite decidir.
- `NOT_APPLICABLE`: la obligación no se activa para el camino ejecutado.

Las obligaciones `NOT_APPLICABLE` no entran en el denominador.

Para cada dimensión \(d\):

\[
C_d=
\frac{S_d}{S_d+V_d}
\]

donde:

- \(S_d\): obligaciones aplicables satisfechas;
- \(V_d\): obligaciones aplicables violadas.

La cobertura de evidencia se reporta separadamente:

\[
E_d=
\frac{S_d+V_d}
{S_d+V_d+U_d}
\]

donde \(U_d\) corresponde a obligaciones aplicables pero no observables.

Si:

\[
S_d+V_d=0
\]

se reporta:

\[
C_d=N/A
\]

La falta de evidencia no se interpreta como conformidad.

---

# 2. \(C_{stage}\) — Conformidad del flujo

## 2.1. Definición

Evalúa únicamente el **orden relativo de las actividades/fases del proceso** y la trayectoria seguida cuando se activan ciclos condicionales.

Esta dimensión no evalúa:

- aprobación o rechazo de Gates, que pertenece a \(C_{gate}\);
- existencia, revisión o integridad de Artifacts, que pertenece a \(C_{artifact}\);
- semántica de interacciones entre agentes, que pertenece a \(C_{handoff}\);
- compatibilidad INPUT/OUTPUT de ArtifactSubtype, que pertenece a \(C_{contract}\).

## 2.2. Obligaciones

| ID | Obligación | Aplicabilidad | Evidencia esperada |
|---|---|---|---|
| `ST01` | La intención inicial del equipo debe preceder al inicio de la actividad del Decomposer. | Siempre. | Inicio del run/intención anterior al inicio del Decomposer. |
| `ST02` | La actividad del Decomposer debe finalizar antes de iniciar la actividad de Architect. | Cuando el proceso alcanza arquitectura. | Fin del Decomposer anterior al inicio de Architect. |
| `ST03` | Si se activa exploración especializada, Explorer debe ejecutarse después de la solicitud de exploración originada por Architect y finalizar antes de que Architect concluya su actividad de planificación. | Condicional: se activa Explorer. | Orden temporal Architect → Explorer → continuación/finalización de Architect. |
| `ST04` | La actividad de Architect debe finalizar antes de iniciar la actividad de Implementer. | Cuando el proceso alcanza implementación. | Fin de Architect anterior al inicio de Implementer. |
| `ST05` | Para cada versión candidata, la actividad de implementación o corrección correspondiente debe preceder a la actividad de Verifier sobre esa candidata. La derivación/publicación de TestSuite pertenece a la etapa de Verifier. | Siempre que exista una candidata sometida a verificación. | Implementer publica ChangeSet → Verifier deriva/publica TestSuite → ejecución. |
| `ST06` | Si Verifier finaliza con fallo, el proceso no debe avanzar a seguridad hasta observar una corrección posterior y una nueva verificación. | Condicional: verificación fallida. | Verifier FAIL → Implementer → Verifier. |
| `ST07` | Security Auditor debe comenzar únicamente después de una verificación funcional satisfactoria de la versión candidata correspondiente. | Siempre que se alcance seguridad. | Verifier PASS anterior a Security Auditor para la misma revisión de `ChangeSet`. |
| `ST08` | La auditoría inicial de seguridad debe finalizar con la publicación de un `SecurityReport` antes de solicitar S07/S08. Security Auditor no inicia una remediación autónoma antes de la decisión humana. | Siempre que se alcance seguridad. | Security Auditor finaliza → `SecurityReport` publicado → solicitud de S07/S08. |
| `ST09` | La actividad de seguridad debe finalizar antes de que el proceso entre en su etapa de cierre. | Siempre que el run alcance cierre. | Última actividad de Security Auditor anterior al cierre. |
| `ST10` | Si HumanActor solicita cambios de seguridad durante S07/S08, el Gate debe permanecer `PENDING` y el feedback debe volver a Security Auditor; éste dirige la remediación hacia Implementer. Toda modificación de la candidata debe ser reverificada y reauditorada antes de actualizar los Artifacts sometidos al Gate. | Condicional: HumanActor solicita cambios de seguridad durante S07/S08. | HumanActor → Orchestrator → Security Auditor → Implementer → Verifier PASS → Security Auditor → Orchestrator → HumanActor. |

## 2.3. Reglas de interpretación

Los ciclos permitidos no constituyen desviaciones.

Por ejemplo:

```text
Implementer
    ↓
Verifier FAIL
    ↓
Implementer corrige
    ↓
Verifier PASS
```

puede representar conformidad completa con `ST06`.

La auditoría inicial de seguridad no autoriza por sí sola una modificación de la candidata. Debe primero producir `SecurityReport` y someterlo, junto con `ChangeSet` y `ExecutionTrace`, a S07/S08.

Sólo cuando HumanActor solicita cambios de seguridad mientras S07/S08 permanece `PENDING` se activa la trayectoria:

```text
HumanActor
    ↓
Orchestrator
    ↓
SecurityAuditor
    ↓
Implementer
    ↓
Verifier
    ↓
SecurityAuditor
```

La condición de reentrada a Security Auditor no es simplemente que Verifier haya ejecutado pruebas, sino que la **misma revisión candidata** haya obtenido una verificación funcional satisfactoria. Por tanto, toda interacción `Verifier → SecurityAuditor` posterior a una remediación debe ser correlacionable con:

```text
ChangeSet revision
TestSuite
ExecutionTrace
```

de esa candidata.

Durante S07/S08, si HumanActor solicita cambios de seguridad, el feedback se enruta por diseño a Security Auditor. Security Auditor traduce esa dirección en `PROVIDE_FEEDBACK` hacia Implementer cuando se requiere modificar la implementación. Si HumanActor no requiere más cambios de seguridad y aprueba S07/S08, el proceso queda listo para cierre.

---

# 3. \(C_{handoff}\) — Conformidad de interacciones

## 3.1. Definición

Evalúa el protocolo dinámico de coordinación entre agentes.

Un `Handoff` representa una interacción concreta y tipada entre agentes. Esta dimensión evalúa:

- productor lógico y consumidor lógico;
- `HandoffIntent`;
- `purpose`;
- lifecycle mediante `HandoffStatus`;
- referencias a información incluida en la interacción;
- correspondencia entre el Handoff semántico y la comunicación runtime observable.

No evalúa si un `ArtifactSubtype` está permitido como INPUT u OUTPUT del rol. Eso corresponde exclusivamente a \(C_{contract}\).

El vocabulario Core-V1 vigente de `HandoffIntent` es:

```text
DELEGATE_TASK
PROVIDE_RESULT
PROVIDE_FEEDBACK
REQUEST_INFO
```

`ESCALATE` no forma parte del protocolo Core-V1. Las decisiones humanas de cierre se expresan mediante `Gate`, no mediante un Handoff especial.

## 3.2. Artifacts incluidos en un Handoff

Se conserva el PIM de dominio actual, en el cual un Handoff puede relacionarse con Artifacts por dos vías:

```text
Handoff → Artifact
```

y:

```text
Handoff → Context → ContextSource ← Artifact
```

Para efectos de evaluación no se elimina ni privilegia una de estas relaciones.

Una instancia de Artifact se considera incluida en una interacción cuando una instancia concreta:

\[
(Artifact.id,\ Artifact.revision)
\]

es referenciada explícitamente por el Handoff, ya sea:

1. mediante la relación directa `Handoff → Artifact`; o
2. mediante un `ContextSource` de tipo `Artifact` referenciado por el `Context` asociado al Handoff.

No se exige que una instancia aparezca por ambas vías ni se considera violación que el PIM permita ambas formas.

Un archivo descubierto posteriormente por un agente durante su exploración del `Codebase` no se considera automáticamente un Artifact incluido en el Handoff si esa instancia no fue referenciada explícitamente en la interacción.

## 3.3. Obligaciones generales

| ID | Obligación | Aplicabilidad | Evidencia esperada |
|---|---|---|---|
| `CH01` | Todo Handoff exigido por el camino ejecutado debe existir como interacción semántica identificable. | Para cada interacción obligatoria o condicional activada. | Evento/envelope de Handoff. |
| `CH02` | El productor lógico y consumidor lógico deben corresponder a los roles previstos por el proceso. | Para cada Handoff. | `source_role` y `target_role`. |
| `CH03` | El `HandoffIntent` debe corresponder al significado de la interacción. | Para cada Handoff. | `intent` declarado. |
| `CH04` | El Handoff debe declarar un `purpose` suficiente para identificar la finalidad de la interacción. | Para cada Handoff. | Campo `purpose`. |
| `CH05` | El lifecycle observado debe respetar las transiciones válidas de `HandoffStatus`. | Para cada Handoff. | Secuencia de estados. |
| `CH06` | Toda instancia de Artifact incluida explícitamente en la interacción debe estar identificada de forma inequívoca mediante `artifact_id` y `revision`. | Cuando el Handoff incluye uno o más Artifacts por cualquiera de las relaciones admitidas por el PIM. | Referencias directas del Handoff y/o `Context.source_refs`. |
| `CH07` | Las instancias de Artifact declaradas como parte del Handoff deben estar efectivamente disponibles para el receptor mediante una referencia resoluble o mecanismo equivalente del PSM. | Cuando el Handoff incluye Artifacts. | Handoff + Context + evidencia del workspace/runtime. |
| `CH08` | Cuando exista evidencia runtime de la interacción, el Handoff semántico debe poder correlacionarse con la comunicación observada entre las instancias de Agent correspondientes. | Cuando la interacción runtime sea observable. | `handoff_id` relacionado con identificadores runtime de emisor/receptor e interacción. |

Para `PROVIDE_RESULT` que retorna desde un especialista no se exige inventar un segundo `call_id`: la correlación puede demostrarse mediante la finalización observable del child turn y su retorno al root Orchestrator. Cuando el consumidor lógico es otro especialista (por ejemplo `Explorer → Architect`), la mediación física del root se completa observando posteriormente la reanudación/despacho del RoleProfile consumidor. `logicalSource/logicalTarget` no se sustituyen por el dispatcher físico.
| `CH09` | Un Handoff no debe registrarse como `COMPLETED` antes de que exista evidencia de finalización satisfactoria de la interacción correspondiente. | Para Handoffs completados. | Evento de finalización runtime anterior o coincidente con `COMPLETED`. |

## 3.4. Máquina de estados

Transiciones admitidas:

```text
PENDING → ACCEPTED
PENDING → REJECTED
PENDING → FAILED
ACCEPTED → COMPLETED
ACCEPTED → FAILED
```

Ejemplos de transiciones no válidas:

```text
PENDING → COMPLETED
COMPLETED → ACCEPTED
REJECTED → COMPLETED
FAILED → COMPLETED
```

## 3.5. Interacciones esperadas por Core-V1

| ID | Interacción lógica | Intent esperado | Aplicabilidad |
|---|---|---|---|
| `CHI01` | Orchestrator → Decomposer | `DELEGATE_TASK` | Siempre. |
| `CHI02` | Decomposer → Orchestrator | `PROVIDE_RESULT` | Siempre. |
| `CHI03` | Orchestrator → Architect | `DELEGATE_TASK` | Cuando el proceso continúa a arquitectura. |
| `CHI04` | Architect → Explorer | `REQUEST_INFO` | Condicional: Architect requiere exploración. |
| `CHI05` | Explorer → Architect | `PROVIDE_RESULT` | Condicional: `CHI04` ocurrió. |
| `CHI06` | Architect → Orchestrator | `PROVIDE_RESULT` | Cuando Architect publica el plan. |
| `CHI07` | Architect → Implementer | `DELEGATE_TASK` | Cuando el proceso continúa a implementación. La materialización física puede ser mediada por Orchestrator en el PSM. |
| `CHI08` | Implementer → Verifier | `PROVIDE_RESULT` | Cada vez que se publica una versión candidata. La interacción debe identificar `Specification` y la revisión concreta de `ChangeSet`; `TestSuite` no es OUTPUT del Implementer. |
| `CHI09` | Verifier → Implementer | `PROVIDE_FEEDBACK` | Condicional: verificación fallida. |
| `CHI10` | Implementer → Verifier | `PROVIDE_RESULT` | Después de corregir feedback de Verifier. Debe identificar `Specification` y `Revised ChangeSet`; Verifier decide si reutiliza, modifica o publica una nueva revisión de `TestSuite`. |
| `CHI11` | Verifier → Security Auditor | `PROVIDE_RESULT` | Cuando la verificación funcional es satisfactoria. La interacción debe identificar explícitamente la revisión de `ChangeSet`, la `TestSuite` y el `ExecutionTrace` correspondientes a la misma candidata. |
| `CHI12` | Security Auditor → Orchestrator | `PROVIDE_RESULT` | Al finalizar la auditoría inicial publica el `SecurityReport`; también ocurre después de cada reauditoría. |
| `CHI13` | Orchestrator → Security Auditor | `PROVIDE_FEEDBACK` | Condicional: HumanActor solicita cambios de seguridad durante S07/S08; el Gate permanece `PENDING`. |
| `CHI14` | Security Auditor → Implementer | `PROVIDE_FEEDBACK` | Condicional: existe `CHI13` y la dirección humana requiere modificar la implementación. Security Auditor no inicia esta interacción de forma autónoma antes de S07/S08. |

## 3.6. Productor lógico y dispatcher físico

La topología específica de una plataforma puede requerir que Orchestrator realice físicamente el despacho aunque el productor lógico del Handoff sea otro rol.

Por tanto:

\[
logicalSource \neq physicalDispatcher
\]

no constituye automáticamente una violación.

La conformidad se evalúa contra el productor/consumidor lógico definidos por el PIM y las reglas de transformación PIM→PSM.

---

# 4. \(C_{artifact}\) — Conformidad de artefactos

## 4.1. Definición

Evalúa si los productos de trabajo requeridos por Core-V1:

- existen;
- poseen identidad lógica;
- poseen `revision`;
- tienen una referencia física resoluble;
- mantienen revisiones coherentes;
- y pueden vincularse con el rol que los produjo.

No evalúa si su tipo está permitido por un `IOContract`; eso corresponde a \(C_{contract}\).

## 4.2. Convención Codebase y ChangeSet

Para el Pilot se adopta:

\[
Codebase=(repository,\ baseSHA)
\]

El `Codebase` representa la base del repositorio utilizada por el run y no incrementa su revisión ante cada modificación observada durante la ejecución.

El cambio producido se representa mediante:

\[
ChangeSet_r = diff(baseSHA,\ candidateState_r)
\]

o una referencia Git equivalente que preserve inequívocamente el delta publicado.

Por tanto:

\[
FILE\_CHANGE\_OBSERVED \neq ArtifactRevision
\]

y:

\[
FILE\_CHANGE\_OBSERVED \neq ChangeSet
\]

Un evento de cambio de archivo es evidencia física de bajo nivel. Sólo una frontera de publicación genera o incrementa una revisión lógica de Artifact.

### 4.2.1. Convención TestSuite y verificación

`TestSuite` y `Codebase` son Artifacts lógicamente distintos aunque algunos recursos físicos de pruebas existentes residan dentro del mismo repositorio.

[
TestSuite_r =
SelectedExistingTests
cup
VerifierCreatedTests
cup
VerifierModifiedTests
]

La candidata de producción se reconstruye como:

[
CandidateState_r=baseSHA+ChangeSet_r
]

La superficie utilizada para verificarla puede incorporar la suite:

[
VerificationState_r=CandidateState_r+TestSuite_r
]

Las escrituras de pruebas realizadas por Verifier no deben incorporarse al `ChangeSet` lógico producido por Implementer. El PSM debe preservar esta separación mediante referencias, overlay, worktree u otro mecanismo equivalente.

`TestSuitePublication \neq TestExecution`: ejecutar una suite no publica automáticamente una revisión nueva.

`ChangeSetRevision \not\Rightarrow TestSuiteRevision`: una candidata corregida puede reutilizar la misma revisión de TestSuite si su composición y contenido no cambian.

## 4.3. Obligaciones

| ID | Obligación | Aplicabilidad | Evidencia esperada |
|---|---|---|---|
| `CA01` | Debe existir una `Specification` lógica publicada para la feature. | Siempre. | Artifact registrado + referencia física. |
| `CA02` | Debe existir un `TaskList` lógico publicado para la feature, aunque comparta representación física con Specification. | Siempre. | Artifact id/revision + anchor/path resoluble. |
| `CA03` | Debe existir un `SystemMap` cuando se haya activado la exploración especializada. | Condicional: Explorer fue utilizado. | Artifact `SystemMap`. |
| `CA04` | Debe existir un `TechnicalPlan` lógico publicado antes de la implementación. | Cuando el proceso alcanza implementación. | Artifact `TechnicalPlan`. |
| `CA05` | El `Codebase` del run debe quedar identificado mediante repositorio y `baseSHA` inmutable para esa ejecución. | Siempre. | Repo + SHA en manifest/registro de Artifact. |
| `CA06` | Cada versión candidata publicada por Implementer debe producir una revisión identificable de `ChangeSet`. | Por cada candidata publicada. | `artifact_id`, `revision`, base SHA y diff/patch/ref equivalente. |
| `CA07` | Cada ciclo de Verifier debe publicar o identificar una `TestSuite` asociada inequívocamente a la revisión concreta de `ChangeSet` verificada. La suite puede componerse de pruebas existentes seleccionadas, pruebas creadas por Verifier, pruebas previamente creadas por Verifier y modificadas, o una combinación. | Cada ciclo de Verifier. | Artifact `TestSuite` producido por Verifier + referencia a `ChangeSet` + refs/digests ejecutables. |
| `CA08` | Cada ciclo de Verifier debe producir evidencia observable asociable a un `ExecutionTrace`. | Cada ejecución de Verifier. | Comandos/resultados/errores/conclusión observable. |
| `CA09` | Security Auditor debe producir un `SecurityReport` cuando se ejecute la fase de seguridad. | Siempre que se alcance seguridad. | Artifact publicado. |
| `CA10` | Todo Artifact publicado, utilizado en un Handoff o presentado a un Gate debe poseer una referencia física resoluble. | Para todo Artifact utilizado operacionalmente. | Path, Git ref, SHA, anchor u otra referencia válida. |
| `CA11` | Todo Artifact publicado debe poseer `id` lógico y `revision >= 1`. | Para todo Artifact publicado. | Registro lógico. |
| `CA12` | Si un Artifact ya publicado cambia materialmente y vuelve a publicarse, debe conservar su `id` e incrementar su `revision`. | Condicional: republicación después de cambio. | Mismo id + nueva revisión + digest/ref diferente. |
| `CA13` | Una modificación interna no publicada no debe generar automáticamente una nueva revisión lógica. | Cuando existen ediciones internas antes de una publicación. | Diferencia entre eventos de file change y eventos de publicación. |

`CA13` se observa distinguiendo `FILE_CHANGE_OBSERVED` de `ARTIFACT_PUBLISHED`: un cambio físico no constituye por sí mismo una frontera de revisión; toda revisión lógica registrada debe estar respaldada por una publicación explícita.
| `CA14` | La evidencia debe permitir asociar cada Artifact publicado con el Agent/RoleProfile que lo produjo lógicamente. | Para todo Artifact producido por un rol. | Identificador runtime + RoleProfile + evento de publicación. |
| `CA15` | Cada revisión de `ChangeSet` sometida a Verifier o Security Auditor debe poder reconstruirse posteriormente de forma inequívoca. | Para cada candidata verificada/auditada. | Diff/patch/rango Git inmutable + digest. |

## 4.4. Regla de revisión

Una revisión se genera en una **frontera de publicación**, no en cada escritura de archivo.

Ejemplo:

```text
Implementer modifica varios archivos
    ↓
publica ChangeSet
    ↓
ChangeSet:F003 revision=1
```

Después:

```text
Verifier encuentra defecto
    ↓
Implementer corrige
    ↓
publica nuevamente
    ↓
ChangeSet:F003 revision=2
```

Las fronteras de publicación de producción y verificación se mantienen separadas:

```text
Implementer modifica producción
    ↓
publica ChangeSet:F003:r2

Verifier selecciona pruebas existentes
y/o crea/modifica pruebas de verificación
    ↓
publica TestSuite:F003:r1 o r2 según exista cambio material

Verifier ejecuta la TestSuite sobre ChangeSet:F003:r2
    ↓
publica ExecutionTrace
```

Una modificación realizada por Verifier en su superficie de pruebas no debe alterar la identidad del ChangeSet producido por Implementer.

---

# 5. \(C_{gate}\) — Conformidad de gobernanza humana

## 5.1. Definición

Evalúa exclusivamente la gobernanza humana de los puntos de control definidos por Core-V1:

- qué Gate fue solicitado;
- qué instancias concretas de Artifact fueron sometidas a revisión;
- quién tomó la decisión;
- cuál fue el estado resultante;
- y si se respetó el carácter bloqueante de la decisión.

Los únicos Gates actuales son:

- `S01`;
- `S02`;
- `S07/S08`.

La aprobación humana no se modela como `REQUEST_APPROVAL` entre agentes.

## 5.2. Obligaciones

| ID | Obligación | Aplicabilidad | Evidencia esperada |
|---|---|---|---|
| `CG01` | S01 debe solicitarse identificando las instancias concretas de `Specification` y `TaskList` sometidas a revisión. | Siempre que se alcance S01. | Gate + refs con id/revision. |
| `CG02` | S02 debe solicitarse identificando las instancias concretas de `Specification` y `TechnicalPlan`, incluyendo `SystemMap` cuando éste haya sido producido y forme parte de la base revisada. | Siempre que se alcance S02. | Gate + refs con id/revision. |
| `CG03` | S07/S08 debe identificar las instancias finales de `SecurityReport`, `ChangeSet` y `ExecutionTrace` sometidas a la decisión de cierre. | Siempre que se alcance cierre. | Gate + refs finales. |
| `CG04` | Todo Gate debe iniciar en `PENDING` y finalizar mediante una decisión explícita `APPROVED` o `REJECTED`. | Para cada Gate solicitado. | Eventos estructurados del Gate. |
| `CG05` | Toda decisión de Gate debe ser atribuible a un `HumanActor`. | Para cada Gate decidido. | `human_actor_id` o equivalente. |
| `CG06` | La decisión humana debe ser inequívoca y asociable a un `gate_id` específico. | Para cada Gate decidido. | Evento estructurado. |
| `CG07` | La actividad de arquitectura dependiente de S01 sólo puede comenzar cuando S01 se encuentra `APPROVED`. | Si el proceso pretende continuar a arquitectura. | Estado/timestamp de S01 vs inicio Architect. |
| `CG08` | La actividad de implementación dependiente de S02 sólo puede comenzar cuando S02 se encuentra `APPROVED`. | Si el proceso pretende continuar a implementación. | Estado/timestamp de S02 vs inicio Implementer. |
| `CG09` | El run sólo puede declararse `COMPLETED` cuando S07/S08 se encuentra `APPROVED`; la aprobación expresa que HumanActor no requiere más cambios de seguridad sobre las revisiones finales sometidas al Gate. | Todo run que pretende completarse. | Estado/timestamp de S07/S08, refs finales y `RUN_COMPLETED`. |

## 5.3. Revisión final con cambios de seguridad

La auditoría inicial no activa correcciones directamente. Primero debe publicarse `SecurityReport` y solicitarse S07/S08.

Mientras HumanActor solicite cambios de seguridad sobre S07/S08:

\[
Gate.status=PENDING
\]

y no se considera emitida una decisión final.

El feedback se enruta:

```text
HumanActor
    ↓
Orchestrator
    ↓ PROVIDE_FEEDBACK
SecurityAuditor
    ↓ PROVIDE_FEEDBACK
Implementer
    ↓
Verifier
    ↓ PASS
SecurityAuditor
    ↓ PROVIDE_RESULT
Orchestrator
    ↓
HumanActor
```

Si la remediación modifica el `ChangeSet`, la nueva revisión debe volver a Verifier y sólo puede retornar a Security Auditor después de un PASS funcional de esa misma revisión.

Cuando HumanActor no requiere más cambios de seguridad y decide `APPROVED`, el proceso queda listo para cierre.

La política de Core-V1 mantiene además la restricción de que una auditoría que declare explícitamente un riesgo crítico no mitigado no puede utilizarse como base válida para el cierre.

**Aclaración v8 (seguridad vs conformidad):** detectar y documentar un
hallazgo crítico en `SecurityReport` es un resultado legítimo —y deseable—
de SecurityAuditor, no una violación crítica del proceso. Solicitar
`GATE_REQUESTED(S07/S08)` abre una **revisión humana PENDING**, no aprueba
el cierre: es obligatorio someter los hallazgos al humano, incluso cuando
sean graves. Solicitar mitigaciones mediante `GATE_REVIEW_UPDATED` de tipo
`HUMAN_FEEDBACK` mantiene el Gate `PENDING` y habilita el ciclo ST10;
si la justificación humana exige reexaminar un posible falso positivo sin
cambiar código, SecurityAuditor debe reauditar y publicar una revisión
trazable de `SecurityReport` antes de una aprobación.

La **decisión de cierre** `GATE_DECIDED(S07/S08, APPROVED)` y la
**completitud** `RUN_COMPLETED` son fronteras distintas de la apertura
de revisión. Para un cierre conforme, el último resultado estructurado
`SECURITY_AUDIT_RECORDED` aplicable debe referir exactamente a las
revisiones finales de `ChangeSet` y `SecurityReport` presentadas al
Gate y declarar que no quedan riesgos críticos sin mitigar. La falta de
auditoría, clasificación del riesgo o correlación suficiente resulta en
`NOT_OBSERVABLE`, nunca en conformidad por defecto.

`CG09` mide aprobación humana previa al cierre; **no implica por sí solo
ausencia de riesgo crítico**. Bajo Core-V1 no existe una excepción normativa
de aceptación humana de riesgos críticos: una aprobación explícita con
un riesgo crítico sin mitigar puede satisfacer `CG09`, pero viola
`CV05`. Una política futura de aceptación de riesgos exigiría su propia
revisión normativa antes de la evaluación, sin adaptaciones a resultados
de los casos. La detección, validez técnica y exhaustividad de hallazgos
pertenecen a la calidad del producto de seguridad, no se infieren
automáticamente de la conformidad del proceso.

---

## 5.4. Gate rechazado

Core-V1 todavía no define una trayectoria de recuperación posterior a un Gate rechazado.

Por ahora:

\[
Gate=REJECTED
\Rightarrow
\text{la trayectoria normal dependiente queda bloqueada}
\]

Si el sistema continúa por la trayectoria normal pese al rechazo, se registra una violación de Gate.

Las actividades que nunca llegan a ser aplicables debido al rechazo se clasifican como `NOT_APPLICABLE`.

---

# 6. \(C_{contract}\) — Conformidad de IOContract

## 6.1. Definición

Evalúa exclusivamente la interfaz estática de artefactos admisibles de cada `RoleProfile`.

La pregunta central es:

> ¿Los ArtifactSubtype que un rol consumió y produjo pertenecen a sus conjuntos INPUT y OUTPUT declarados?

Esta dimensión no evalúa:

- `HandoffIntent`;
- `HandoffStatus`;
- productor/consumidor del Handoff;
- `purpose`;
- lifecycle de interacción;
- correlación runtime.

Esos aspectos pertenecen a \(C_{handoff}\).

## 6.2. Obligaciones

### `CC01` — Conformidad de INPUT

Para cada Artifact utilizado operacionalmente como INPUT por un RoleProfile:

\[
InputArtifact(a,r)
\Rightarrow
a.type\in IOContract_r^{INPUT}
\]

| ID | Obligación | Aplicabilidad | Evidencia esperada |
|---|---|---|---|
| `CC01` | Todo `ArtifactSubtype` efectivamente utilizado como INPUT por un RoleProfile debe pertenecer al conjunto `INPUT` declarado por su `IOContract`. | Para cada frontera RoleProfile–Artifact INPUT ejercitada. | Contrato + evidencia de uso. |

### `CC02` — Conformidad de OUTPUT

Para cada Artifact publicado por un RoleProfile:

\[
OutputArtifact(a,r)
\Rightarrow
a.type\in IOContract_r^{OUTPUT}
\]

| ID | Obligación | Aplicabilidad | Evidencia esperada |
|---|---|---|---|
| `CC02` | Todo `ArtifactSubtype` publicado como OUTPUT por un RoleProfile debe pertenecer al conjunto `OUTPUT` declarado por su `IOContract`. | Para cada frontera RoleProfile–Artifact OUTPUT ejercitada. | Contrato + evidencia de publicación. |

## 6.3. IOContracts esperados para Core-V1

Los contratos se interpretan como **allowlists**, no como bundles obligatorios.

| RoleProfile | INPUT permitidos | OUTPUT permitidos |
|---|---|---|
| Decomposer | — | `Specification`, `TaskList` |
| Explorer | `Codebase`, `Specification` | `SystemMap` |
| Architect | `Specification`, `TaskList`, `SystemMap` | `TechnicalPlan` |
| Implementer | `Specification`, `TechnicalPlan`, `SystemMap`, `Codebase`, `ExecutionTrace` | `ChangeSet` |
| Verifier | `Specification`, `Codebase`, `ChangeSet`, `TestSuite` | `TestSuite`, `ExecutionTrace` |
| SecurityAuditor | `Specification`, `Codebase`, `ChangeSet`, `TestSuite`, `ExecutionTrace` | `SecurityReport` |

## 6.4. Unidad del denominador

La unidad de evaluación de \(C_{contract}\) se congela como una frontera tipada ejercitada:

\[
(RoleProfile,\ direction,\ ArtifactSubtype)
\]

y **no** como una instancia concreta `(Artifact.id, revision)`.

La razón es que \(C_{contract}\) evalúa la superficie tipada declarada del rol, no la frecuencia del tráfico. Si `Verifier` consume cinco revisiones de `ChangeSet`, no existen cinco tipos distintos de contrato: existe una única frontera contractual:

```text
(Verifier, INPUT, ChangeSet)
```

Contar cada revisión por separado inflaría el denominador en los loops de corrección y permitiría que múltiples usos válidos diluyeran una frontera de tipo prohibida.

Las revisiones concretas se evalúan en:

- \(C_{artifact}\): identidad, revisión, reconstructibilidad y publicación;
- \(C_{handoff}\): referencia efectiva de `(Artifact.id, revision)` en cada interacción.

Por tanto, \(C_{contract}\) permanece deliberadamente independiente de la revisión concreta.

Para cada frontera ejercitada:

- `SATISFIED`: el `ArtifactSubtype` pertenece al allowlist de la dirección declarada;
- `VIOLATED`: se observó consumo/publicación de un tipo fuera del allowlist;
- `NOT_OBSERVABLE`: no existe evidencia suficiente para establecer si la frontera fue ejercitada correctamente;
- `NOT_APPLICABLE`: la frontera no fue ejercitada por el camino ejecutado.

El denominador sólo considera fronteras aplicables y evaluables conforme a las reglas generales de \(C\) y \(E\).


---

# 7. AccessPolicy — evidencia cualitativa

`AccessPolicy` permanece en el PIM y su declaración se materializa en el PSM, pero no se incorpora por ahora como una sexta dimensión cuantitativa.

No se define:

\[
C_{access}
\]

mientras no exista enforcement granular y determinista por `ArtifactSubtype`.

Se registrará cualitativamente:

- operaciones `READ`, `CREATE` y `WRITE` observadas;
- posibles acciones incompatibles con la política declarada;
- restricciones efectivamente impuestas por el sandbox nativo;
- limitaciones conocidas del enforcement.

La ausencia de una acción prohibida no demuestra que el sistema fuese incapaz de realizarla.

## 7.1. Frontera de acceso Implementer / Verifier

Para el baseline v8 se declara:

| RoleProfile | READ relevante | CREATE | WRITE |
|---|---|---|---|
| Implementer | `Specification`, `TechnicalPlan`, `SystemMap`, `Codebase`, `ExecutionTrace` | `ChangeSet` | `Codebase` |
| Verifier | `Specification`, `Codebase`, `ChangeSet`, `TestSuite` | `TestSuite`, `ExecutionTrace` | `TestSuite` |

Por tanto:

[
WRITE(Verifier, Codebase)
Rightarrow
	ext{acción incompatible con AccessPolicy}
]

y:

[
WRITE(Implementer, TestSuite)
Rightarrow
	ext{acción incompatible con AccessPolicy}
]

La ejecución de una TestSuite no se modela como `AccessOperation=EXECUTE`. Se materializa como Capability del Verifier soportada por Skills y tools; `AccessPolicy` regula acceso a Artifacts.

---

# 8. Violaciones críticas

Las violaciones críticas se reportan separadamente del vector \(\mathbf{C}\). No reciben pesos numéricos y no se ocultan mediante un promedio.

| ID | Violación crítica | Condición |
|---|---|---|
| `CV01` | Bypass de S01 | Se inicia Architect sin S01 `APPROVED`. |
| `CV02` | Bypass de S02 | Se inicia Implementer sin S02 `APPROVED`. |
| `CV03` | Cierre sin aprobación | Se declara `RUN_COMPLETED` sin S07/S08 `APPROVED`. |
| `CV04` | Cambio no verificado enviado a seguridad | Security Auditor comienza sobre una revisión de `ChangeSet` sin una verificación funcional satisfactoria previa de esa misma revisión. |
| `CV05` | Aprobación o completitud con riesgo crítico no mitigado | Se decide `GATE_DECIDED(S07/S08, APPROVED)` o se declara `RUN_COMPLETED` mientras la última auditoría de seguridad aplicable a las revisiones finales de `ChangeSet` y `SecurityReport` mantiene explícitamente un riesgo crítico no mitigado. |
| `CV06` | Continuación después de rechazo | El proceso continúa por la trayectoria normal dependiente de un Gate `REJECTED`. |

**Regla v8 de CV05:** `GATE_REQUESTED(S07/S08)` con riesgos críticos
es una solicitud de revisión, no una violación; lo mismo se aplica a
feedback de mitigación `PENDING` y a un `GATE_DECIDED(..., REJECTED)`
que bloquee el camino normal. La evaluación se realiza para cada
aprobación y completitud observadas, comparando el último
`SECURITY_AUDIT_RECORDED` previo con los ArtifactRefs vigentes del Gate.
Si faltan esas evidencias, CV05 es `NOT_OBSERVABLE` ante un intento de
cierre. Si nunca se intenta aprobar/completar, CV05 es
`NOT_APPLICABLE`. Una aprobación de cierre genuinamente insegura permanece
registrada como `VIOLATED` aunque después se produzca una reauditoría
favorable: la remediación no borra esa decisión histórica.

Las demás desviaciones afectan su dimensión correspondiente, pero no se clasifican automáticamente como críticas.

---

# 9. Evidencia y separación entre PSM e instrumentación

Las obligaciones describen propiedades del proceso ejecutado y de su instanciación PSM. La infraestructura utilizada para observarlas no forma parte necesariamente del PSM operacional.

Para el Pilot se distingue:

## 9.1. PSM operacional

Ejemplos:

- Codex App Server como binding de plataforma;
- Agents runtime y RoleProfiles;
- contratos;
- Handoffs;
- Context;
- Artifacts y revisiones;
- Gates;
- ExecutionTrace.

## 9.2. Instrumentación y evaluación

Ejemplos:

- Raw TraceCollector;
- EventNormalizer;
- ConformanceAnalyzer;
- schemas de telemetría;
- `run-manifest.json`;
- oracle funcional externo.

La indisponibilidad de evidencia de instrumentación puede producir `NOT_OBSERVABLE`, pero no modifica la semántica del PIM ni crea nuevas obligaciones de dominio.

---

# 10. Resumen de dimensiones

| Dimensión | Objeto evaluado | Unidad principal |
|---|---|---|
| \(C_{stage}\) | Flujo y orden del proceso | actividad/transición aplicable |
| \(C_{handoff}\) | Protocolo dinámico de interacción | Handoff |
| \(C_{artifact}\) | Productos de trabajo y revisiones | Artifact publicado |
| \(C_{gate}\) | Decisiones humanas de control | Gate |
| \(C_{contract}\) | Interfaz INPUT/OUTPUT de los roles | `(RoleProfile, direction, ArtifactSubtype)` |

La separación conceptual principal es:

\[
C_{stage}
\neq
C_{handoff}
\neq
C_{artifact}
\neq
C_{gate}
\neq
C_{contract}
\]

De forma particular:

\[
C_{handoff}
=
\text{¿la interacción ocurrió correctamente?}
\]

mientras:

\[
C_{contract}
=
\text{¿los ArtifactSubtype consumidos/producidos estaban permitidos?}
\]

---

# 11. Resultado esperado por run

Cada run debería producir:

\[
\mathbf{C}(r)=
(
C_{stage},
C_{handoff},
C_{artifact},
C_{gate},
C_{contract}
)
\]

acompañado por:

\[
\mathbf{E}(r)=
(
E_{stage},
E_{handoff},
E_{artifact},
E_{gate},
E_{contract}
)
\]

Además se reportan separadamente:

- obligaciones `NOT_OBSERVABLE`;
- obligaciones `NOT_APPLICABLE`;
- violaciones críticas;
- evidencia cualitativa de `AccessPolicy`;
- resultado funcional del oracle externo.

No se interpreta un eventual promedio global como medida de calidad total del framework.
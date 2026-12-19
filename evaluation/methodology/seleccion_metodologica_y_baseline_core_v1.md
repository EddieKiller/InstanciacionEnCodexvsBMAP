# Selección metodológica y baseline canónico — Core-V1

## 1. Propósito

Este documento resume la selección metodológica de casos experimentales para la evaluación del framework Core-V1 y fija el conjunto de artefactos canónicos que deben conservarse como entrada para la generación del repositorio.

La selección busca evaluar el proceso completo de forma **individual en cada caso**:

```text
HumanActor
→ Orchestrator
→ Decomposer
→ S01
→ Architect
→ [Explorer, si corresponde]
→ S02
→ Implementer
→ Verifier
→ SecurityAuditor
→ S07/S08
→ HumanActor
```

Cada tarea debe ofrecer trabajo razonablemente sustantivo para Decomposer, Explorer, Architect, Implementer, Verifier y SecurityAuditor. No se busca maximizar dificultad, sino evitar tanto tareas triviales como tareas tan grandes que el tamaño o la infraestructura dominen el experimento.

## 2. Criterios metodológicos

1. Utilizar FeatureBench V1.1.
2. Preferir instancias `lv1`.
3. Evitar restauraciones triviales de pocos helpers o funciones aisladas.
4. Evitar features excesivamente grandes o con infraestructura compleja.
5. Exigir una oportunidad real de descomposición, exploración, arquitectura, implementación, verificación y auditoría de seguridad.
6. Favorecer tareas donde `SystemMap`, `TechnicalPlan`, `ChangeSet`, `TestSuite`, `ExecutionTrace` y `SecurityReport` sean artefactos justificables.
7. No elegir tareas deliberadamente propensas a fallar sólo para activar loops de feedback.
8. No utilizar gold patches, `test_patch`, resultados de otros modelos ni leaderboards para seleccionar.
9. Preferir repositorios distintos entre los casos formales.
10. Separar Pilot y casos formales para no ajustar el framework sobre las mismas instancias que luego serán evaluadas.

Conceptualmente:

\[
\max_T \min\{D_T,E_T,A_T,I_T,V_T,S_T\}
\]

con una penalización cualitativa:

\[
Score(T)=ProcessCoverage(T)-ScopeRisk(T)-InfrastructureRisk(T)
\]

## 3. Casos experimentales formales

### E1 — MLflow Flask Security Middleware

```text
instance_id:
mlflow__mlflow.93dab383.test_security.98fcde1d.lv1

repository:
mlflow/mlflow

base_sha:
93dab383a1a3fc9882ebc32283ad2a05d79ff70f
```

**Justificación:** middleware de seguridad Flask, allowed hosts/origins, CORS y validación del encabezado `Host`.

Cobertura esperada:

- Decomposer: requisitos de hosts, origins, defaults, CORS y validación.
- Explorer: bootstrap del servidor, configuración y middleware existente.
- Architect: frontera request → middleware → Flask y políticas de configuración.
- Implementer: implementación/restauración del middleware.
- Verifier: pruebas permitidas, rechazadas y regresiones.
- SecurityAuditor: DNS rebinding, Host header, CORS, defaults inseguros y bypasses.

### E2 — Meson Cargo-to-Meson Integration

```text
instance_id:
mesonbuild__meson.f5d81d07.cargotests.8e49c2d0.lv1

repository:
mesonbuild/meson

base_sha:
f5d81d071e411618ca0c1ec270565aa6f4b12dbc
```

**Justificación:** interpretación de manifiestos y lockfiles Cargo, workspaces, dependencias, features y configuración para traducirlos al modelo Meson.

Cobertura esperada:

- Decomposer: parsing, workspaces, dependency mapping, features y configuración.
- Explorer: reconstrucción de los modelos Cargo y Meson.
- Architect: transformación entre ambos modelos.
- Implementer: parsers y conversores.
- Verifier: manifests, workspaces, dependencias y features.
- SecurityAuditor: entradas TOML/config no confiables, paths y dependency/config handling.

### E3 — PyPA Package Metadata Processing and Validation

```text
instance_id:
pypa__packaging.013f3b03.test_metadata.e00b5801.lv1

repository:
pypa/packaging

base_sha:
013f3b03a61fb795587d2b6e0c288656abca1d45
```

**Justificación:** procesamiento, normalización y validación de metadata de paquetes Python.

Cobertura esperada:

- Decomposer: parsing, conversión, campos y reglas de validación.
- Explorer: modelos de metadata, parsers, markers, specifiers y errores.
- Architect: flujo representación → normalización → validación.
- Implementer: reglas y transformaciones.
- Verifier: formatos válidos, inválidos y regresiones.
- SecurityAuditor: metadata no confiable, malformed input y validaciones insuficientes.

## 4. Pilot técnico

La transcripción del chat `Evaluación de tesis` no dejó seleccionada una instancia específica para el Pilot. El Pilot fue definido sólo como una ejecución previa destinada a comprobar que la instrumentación funciona.

### P0 — Metaflow Type Stub Generator

```text
instance_id:
Netflix__metaflow.b390a8d4.test_stub_generator.7bf08c98.lv1

repository:
Netflix/metaflow

base_sha:
b390a8d4459fed4c5e13271a434f9d77e756164c
```

Se selecciona porque no pertenece a ninguno de los tres repositorios experimentales, no es trivial, no es excesivamente grande, exige comprensión del codebase, arquitectura, implementación y verificación, y permite una auditoría razonable sin introducir demasiada infraestructura.

El Pilot no se utiliza para optimizar el framework según el resultado funcional de esta tarea; su propósito es validar la instrumentación.

## 5. Oracle / evaluator

El oracle de FeatureBench se mantiene separado del `ConformanceAnalyzer`.

El framework responde:

> ¿se ejecutó el proceso de acuerdo con Core-V1?

Produce:

\[
\mathbf{C}(r)=
(C_{stage},C_{handoff},C_{artifact},C_{gate},C_{contract})
\]

junto con \(\mathbf{E}(r)\) y violaciones críticas.

FeatureBench responde:

> ¿la solución de software producida satisface funcionalmente la tarea sin introducir regresiones?

Durante la ejecución sólo se exponen:

```text
repository
base_commit
problem_statement
```

No se exponen:

```text
gold patch
test_patch
FAIL_TO_PASS
PASS_TO_PASS
```

Al cierre:

```text
final ChangeSet
      ↓
FeatureBench evaluator
      ↓
Docker / tests ocultos
      ↓
FunctionalAdequacy
```

`FAIL_TO_PASS` representa tests que deben pasar gracias a la feature:

\[
FAIL_{base}\rightarrow PASS_{candidate}
\]

`PASS_TO_PASS` representa tests que ya pasaban y deben continuar pasando:

\[
PASS_{base}\rightarrow PASS_{candidate}
\]

Por tanto:

\[
ProcessConformance \neq FunctionalAdequacy
\]

Ambos resultados deben reportarse por separado.

## 6. Criterio de éxito del Pilot

El Pilot se considera técnicamente satisfactorio si:

1. App Server produce una traza cruda persistible y ordenable.
2. Los threads pueden asociarse mediante `ThreadBindingRegistry`.
3. `Handoff`, `Artifact` y `Gate` validan sus schemas.
4. `EventNormalizer` produce los `FrameworkEvent` necesarios.
5. `ConformanceAnalyzer` clasifica cada obligación aplicable.
6. No quedan obligaciones aplicables `NOT_OBSERVABLE` por deficiencia de instrumentación.
7. Se calculan correctamente \(\mathbf C(r)\), \(\mathbf E(r)\) y las violaciones críticas.
8. El `ChangeSet` final puede reconstruirse desde `baseSHA`.
9. El evaluator externo de FeatureBench puede ejecutarse y producir un resultado válido.

No se exige \(C_d=1\) ni `FunctionalAdequacy=PASS` para considerar exitoso el Pilot técnico.

## 7. Configuración experimental propuesta

```text
benchmark:             FeatureBench
dataset_version:       V1.1
codex_version:         0.166.0
model:                 gpt-5.6-luna
reasoning_effort:      medium
sandbox_mode:          workspace-write
network_access:        false
approval_policy:       never
max_concurrent_agents: 1 subagente concurrente
```

Todos los RoleProfiles deben usar el mismo modelo y el mismo `reasoning_effort`.

## 8. Baseline canónico para generar el repositorio

### CIM

```text
goalModel_CIM_v4.txt
```

Se conserva para trazabilidad de necesidades, actores, objetivos y dependencias de alto nivel.

### PIM de dominio

```text
PIM_Dominio_Core_V1_v5.mmd
```

Estado: **FINAL / CANÓNICO**.

### PIM de secuencia

```text
PIM_Sequence_Core_V1_v5.mmd
```

Estado: **FINAL / CANÓNICO**.

### Transformación PIM → PSM Codex

```text
transformacion_PIM_PSM_Codex_Core_V1_frozen_v2.md
```

Estado: **FROZEN / CANÓNICO**.

### Serialización operacional

```text
serializacion_operacional_core_v1_frozen_v3.md
```

Estado: **FROZEN / CANÓNICO**.

### Identidad runtime y RunManifest

```text
runtime_identity_manifest_core_v1_frozen_v3.md
```

Estado: **FROZEN / CANÓNICO**.

### Obligaciones de conformidad

```text
obligaciones_conformidad_core_v1_v8.md
```

Estado: **FINAL / CANÓNICO**.

### Registro de decisiones

```text
registro_decisiones_pre_repo_core_v1.md
```

Estado: **CANÓNICO**.

### Inventario pre-repositorio

```text
inventario_pre_repo_core_v1_v6.md
```

Estado: **CANÓNICO**.

## 9. Archivos históricos que no deben sobreescribir el baseline

Se conservan para trazabilidad, auditoría o tesis, pero no son fuentes normativas cuando contradicen el baseline final:

```text
SequenceDiagramPIM_v3.1.mmd
Transformación PIM PSM Codex.txt
obligaciones_conformidad_core_v1_v3.md
Auditoría del modelo PIM.txt
RUN 004.txt
RUN 005.txt
Evaluación de tesis.txt
```

También son históricos los archivos antiguos llamados simplemente:

```text
PIM_Sequence_Core_V1.mmd
```

si no corresponden explícitamente a `PIM_Sequence_Core_V1_v5.mmd`.

## 10. Material académico de respaldo

Los papers del corpus, `4.trabajo.tex`, `5.anexos.tex`, `refs.bib` y otros documentos académicos deben conservarse como respaldo de tesis, pero no forman parte del baseline ejecutable del PSM y no necesitan copiarse necesariamente al repositorio Core-V1.

## 11. Precedencia documental

Ante contradicciones:

```text
PIM_Dominio_Core_V1_v5.mmd
PIM_Sequence_Core_V1_v5.mmd
        ↓
transformacion_PIM_PSM_Codex_Core_V1_frozen_v2.md
        ↓
serializacion_operacional_core_v1_frozen_v3.md
runtime_identity_manifest_core_v1_frozen_v3.md
        ↓
obligaciones_conformidad_core_v1_v8.md
        ↓
registro_decisiones_pre_repo_core_v1.md
inventario_pre_repo_core_v1_v6.md
        ↓
transcripciones, runs y versiones históricas
```

El CIM permanece aguas arriba como fuente de necesidades, pero no invalida decisiones posteriores refinadas en PIM/PSM.

## 12. Estado pre-Pilot

El baseline conceptual, la transformación PIM→PSM y el scaffolding ejecutable Core-V1 ya se encuentran materializados en la rama de trabajo. Existen actualmente:

```text
AGENTS.md / Orchestrator
RoleProfiles Codex
Skills
IOContract + AccessPolicy
ArtifactRegistry
ThreadBindingRegistry
Handoff / Context / Gate utilities
App Server client
TraceCollector
EventNormalizer
ConformanceAnalyzer v8
smokes sintéticos hasta SecurityAuditor + S07/S08
frontera sanitizada hacia FeatureBench
runner escalonado P0
preflight / decisiones humanas / cierre / export / fb eval
```

Los smokes sintéticos validaron el scaffolding previo a la incorporación del runner formal. Después de cualquier modificación pre-P0 debe repetirse la suite local completa antes de congelar el SHA experimental.

La siguiente actividad metodológica es ejecutar una única P0 real sobre la instancia Metaflow seleccionada, siguiendo `evaluation/featurebench/RUNBOOK_P0.md`. P0 valida principalmente observabilidad, reproducibilidad e integración del oracle; no se utiliza su resultado funcional para optimizar el framework.

Después de P0 se congela el SHA exacto, las versiones de Codex/FeatureBench y los digests de contratos, RoleProfiles y Skills que se utilizarán sin ajuste específico a los resultados funcionales en E1–E3.

## Actualización normativa anterior al Pilot — CV05 v8

La selección de instancias, configuración experimental y baseline PIM v5
no cambian. Se aclara CV05: hallar vulnerabilidades y abrir la revisión
S07/S08 como PENDING es correcto; sólo una aprobación o completitud con
riesgos críticos explícitamente pendientes en las revisiones auditadas
constituye la violación. Las evidencias insuficientes son
NOT_OBSERVABLE. La v7 permanece como antecedente histórico para
la defensa metodológica de la tesis.

# Identidad runtime y reproducibilidad — Core-V1 (frozen v3)

## ThreadBindingRegistry

Campos congelados:

```json
{
  "thread_id": "thr_42",
  "session_id": "thr_root",
  "agent_id": "A-R017-AR-01",
  "role_profile_id": "architect",
  "parent_thread_id": "thr_root",
  "spawn_call_id": "call_81",
  "bound_at": "2026-10-23T15:00:00-03:00",
  "closed_at": null,
  "evidence_ref": "raw:348"
}
```

Semántica:

- `thread_id`: identidad física de Codex;
- `agent_id`: instancia lógica del PIM;
- `role_profile_id`: RoleProfile activo;
- `parent_thread_id`: relación física de spawn, no productor lógico de Handoff;
- `spawn_call_id`: evidencia de creación;
- `evidence_ref`: referencia a telemetría que respalda el binding.

Nunca se infiere el rol únicamente desde nickname.

## Run manifest

Campos congelados conceptualmente:

```json
{
  "run_id": "R017",
  "run_kind": "pilot",
  "framework_version": "core-v1",
  "pim_domain_version": "Core-V1-v5",
  "pim_sequence_version": "Core-V1-v5",
  "obligations_version": "Core-V1-v8",
  "repository": "...",
  "base_sha": "...",
  "benchmark": "FeatureBench",
  "instance_id": "...",
  "codex_version": "...",
  "model": "...",
  "reasoning_effort": "...",
  "sandbox_mode": "...",
  "contracts_digest": "sha256:...",
  "role_profiles_digest": "sha256:...",
  "skills_digest": "sha256:...",
  "instrumentation_version": "...",
  "normalizer_version": "...",
  "analyzer_version": "...",
  "started_at": "...",
  "finished_at": null
}
```

Para el Pilot formal se mantiene como criterio:
- mismo modelo para todos los roles;
- mismo reasoning effort;
- máximo un subagent concurrente;
- configuración y digests congelados antes del run.
## Alcance de la revisión v3

Los campos del RunManifest y ThreadBinding se mantienen respecto de v2.
La única actualización es `obligations_version = Core-V1-v8` para
identificar la aclaración de CV05 antes del Pilot. V2 queda histórica.

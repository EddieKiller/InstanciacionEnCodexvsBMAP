# E2 — experimento formal

Procedimiento: [RUNBOOK_COMMON.md](../RUNBOOK_COMMON.md). Caso fijo en
[`cases.json`](../cases.json):

| Campo | Valor |
|---|---|
| Label | E2 |
| Instance ID | `mesonbuild__meson.f5d81d07.cargotests.8e49c2d0.lv1` |
| Repository | `mesonbuild/meson` |
| Base SHA | `f5d81d071e411618ca0c1ec270565aa6f4b12dbc` |

Este SHA es el origen oficial. `prepare` debe crear y verificar un workspace
enmascarado nuevo antes de `check` y de cualquier agente.

Usar exactamente el baseline y el procedimiento de E1 y E3.

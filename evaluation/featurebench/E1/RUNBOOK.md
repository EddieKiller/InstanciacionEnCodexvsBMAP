# E1 — experimento formal

Procedimiento: [RUNBOOK_COMMON.md](../RUNBOOK_COMMON.md). Caso fijo en
[`cases.json`](../cases.json):

| Campo | Valor |
|---|---|
| Label | E1 |
| Instance ID | `mlflow__mlflow.93dab383.test_security.98fcde1d.lv1` |
| Repository | `mlflow/mlflow` |
| Base SHA | `93dab383a1a3fc9882ebc32283ad2a05d79ff70f` |

Este SHA es el origen oficial. `prepare` debe crear y verificar un workspace
enmascarado nuevo antes de `check` y de cualquier agente.

Exige baseline E1–E3 aprobado y congelado después de P0.

# E3 — experimento formal

Procedimiento: [RUNBOOK_COMMON.md](../RUNBOOK_COMMON.md). Caso fijo en
[`cases.json`](../cases.json):

| Campo | Valor |
|---|---|
| Label | E3 |
| Instance ID | `pypa__packaging.013f3b03.test_metadata.e00b5801.lv1` |
| Repository | `pypa/packaging` |
| Base SHA | `013f3b03a61fb795587d2b6e0c288656abca1d45` |

Este SHA es el origen oficial. `prepare` debe crear y verificar un workspace
enmascarado nuevo antes de `check` y de cualquier agente.

Usar exactamente el baseline y el procedimiento de E1 y E2.

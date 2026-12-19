# P0 — piloto instrumental

Procedimiento: [RUNBOOK_COMMON.md](../RUNBOOK_COMMON.md). Caso fijo en
[`cases.json`](../cases.json):

| Campo | Valor |
|---|---|
| Label | P0 |
| Instance ID | `Netflix__metaflow.b390a8d4.test_stub_generator.7bf08c98.lv1` |
| Repository | `Netflix/metaflow` |
| Base SHA | `b390a8d4459fed4c5e13271a434f9d77e756164c` |

Este SHA identifica el origen oficial. Ejecutar `stage → prepare → check`
según el procedimiento común; el workspace de los agentes parte del commit
preparado y su árbol debe coincidir con el de `fb infer`.

P0 prueba integridad del transporte, captura D27, Gates humanos auténticos,
reconstrucción exacta del patch y resultado del oracle atribuible. Un FAIL
funcional auténtico es válido. Antes de E1–E3, el investigador audita P0,
resuelve sólo defectos instrumentales bloqueantes y aprueba expresamente el
baseline definitivo. No se adapta el tratamiento para mejorar este caso.

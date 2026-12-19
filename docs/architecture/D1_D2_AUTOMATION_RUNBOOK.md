# Core-V1 — Diagnóstico nativo automático D1/D2

Este procedimiento distingue capacidad técnica de delegación (D1) de adhesión
autónoma al proceso Core-V1 (D2). No certifica conformidad completa ni sustituye
las Gates humanas o FeatureBench P0.

El driver crea worktrees limpios, ejecuta ambos casos mediante el runner
observacional existente y conserva `summary.json`, logs, runs y trazas raw.
La ausencia de `spawnAgent`, la falta de historial completo o un error de
transporte se conservan como evidencia; nunca se convierten en PASS.

Ejemplo:

```powershell
python scripts/core_v1_d1_d2.py --from-run-id H1-SMOKE-A1-C2-20261117-01
```

D1 contiene una instrucción explícita de delegación para medir capacidad técnica.
D2 reutiliza únicamente la tarea original para medir comportamiento autónomo.
Ninguno de los dos casos aprueba S01 ni declara conformidad Core-V1 completa.

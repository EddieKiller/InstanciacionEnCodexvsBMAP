# Plan ejecutable — validación de CODEX_HOME aislado (D23)

**Rama:** `feature/codex_home` (desde `design/agent-led-observability-20261118` @ `8f9679d2a9e69a521f3e2905fe129036ff4b2519`).  
**Tipo:** desarrollo/smoke exploratorio, **no P0 ni E1–E3**.  
**Trabajo en repositorio:** implementación de opción C; no instalar opción B.

## Fase 0 — Preparación segura

1. `git fetch` y `git switch feature/codex_home`. Confirmar HEAD, branch y working tree local; no limpiar ni sobrescribir modificaciones preexistentes.
2. Elegir un nuevo run ID, descriptor FeatureBench **sanitizado** y un checkout independiente cuyo `HEAD` coincida exactamente con `base_sha` y esté limpio.
3. Comprobar que el checkout no recibió archivos Core-V1 (no copiar `AGENTS.md`, `.codex/`, `.agents/`).
4. Comprobar `codex --version`, modelo, acceso a la API o autenticación explícita, y que las fuentes `AGENTS.md`, Skills, RoleProfiles, modelos y contratos están en el commit base.

## Fase 1 — Pruebas locales

Instalar dependencias del proyecto y ejecutar:

```powershell
python -m pip install -e '.[test]'
python -m pytest -q tests/test_codex_home.py tests/test_observational_runner.py tests/test_trace_collector.py
python -m pytest -q
```

Registrar comandos, resultados, errores y estado Git. Ninguna prueba sintética demuestra por sí sola funcionamiento real de Codex App Server.

## Fase 2 — Smoke real aislado

Con un descriptor sanitizado y baseline conocido, desde PowerShell:

```powershell
python scripts/run_observational_core_v1.py `
  --run-id OBS-CODEX-HOME-S01-01 `
  --task "C:\\ruta\\task-sanitized.json" `
  --target-repo "C:\\ruta\\checkout-objetivo" `
  --auth-file "$env:USERPROFILE\.codex\auth.json"
```

`--auth-file` es optativo cuando ya existe un `OPENAI_API_KEY` válido en el entorno, pero se requiere una vía de autenticación explícita. Nunca incluir claves en comandos, manifiestos o reportes.

Verificar que:
- `.framework/runs/<run-id>/codex-home-provisioning.json` identifica y hashea todos los archivos no secretos;
- el `codex_home` indicado en ese manifiesto está **fuera del directorio de evidencias y fuera del checkout objetivo**;
- `CODEX_HOME/AGENTS.md` existe como fuente global;
- se materializaron `agents/`, `skills/` y `core-v1-reference/`;
- `thread/start` y `turn/start` conservaron el mismo `cwd` objetivo;
- `instructionSources` y/o evidencia equivalente muestran carga efectiva de instrucciones;
- la actuación presenta `spawnAgent` hacia Decomposer y `wait_agent`/sincronización real;
- el resultado del especialista produce Specification y TaskList legítimos;
- el root solicita S01 `PENDING` sin avanzar ni aprobarlo ficticiamente;
- no se editaron archivos de producción antes de una aprobación humana cuando el proceso lo prohíbe.

## Fase 3 — Auditoría sin circularidad

Indexar la traza sólo para navegación:

```powershell
python scripts/index_native_agent_traces.py --run-id OBS-CODEX-HOME-S01-01
```

Aplicar `evaluation/methodology/PROTOCOLO_AUDITORIA_CUALITATIVA_CORE_V1.md` (v0.2) sobre la traza JSON-RPC y el historial nativo. Clasificar **por obligación** según v8, con evidencias y contraevidencias, no números agregados. Diferenciar `TURN_COMPLETED` de S01 solicitado, y de un `RUN_COMPLETED` semántico.

## Fase 4 — Decisión

- Si existe delegación y resultado auténticos con S01 `PENDING`, documentar la solución C como candidata; seguir verificando compatibilidad y aislamiento antes de promover el Pilot.
- Si falla, **no inferir automáticamente que la causa fue CODEX_HOME**. Diagnosticar por separado permisos, `multiAgentMode`, descubrimiento de Skills, prioridad de instrucciones o autenticación.
- Si C resulta inviable tras diagnóstico, proponer la opción B como decisión nueva, en rama nueva y con un checkout temporal, nunca contaminando el baseline de evaluación.

## Producto de salida

Guardar: SHA inicial/final, árbol del checkout, comandos/resultados, manifiesto de configuración, trazas raw e índice, auditoría cualitativa y conclusión limitada. **No compartir la ruta privada `codex_home` ni incluir `auth.json` en evidencias. Eliminar el HOME temporal tras la auditoría y sólo cuando Codex haya terminado.**

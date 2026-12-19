# D23 — CODEX_HOME aislado por ejecución para Core-V1

**Fecha:** 2026-11-18  
**Estado:** Implementación exploratoria; **no validada aún con Codex real**.  
**Rama origen:** `design/agent-led-observability-20261118`  
**Commit de origen:** `8f9679d2a9e69a521f3e2905fe129036ff4b2519`  
**Rama de implementación:** `feature/codex_home`  
**Decisiones preservadas:** D20 (auditoría cualitativa), D21 (Orchestrator dirige; Python observa), D22 (sin índices agregados).  
**Alternativa de contingencia:** instalación controlada del scaffolding en checkout temporal (opción B), **no implementada ni activada automáticamente**.

## Hecho que motiva la decisión

En el smoke `OBS-SMOKE-S01-20261118-01` (Codex CLI 0.166.0) la captura se finalizó, pero no se observó `spawnAgent` ni thread Decomposer, ni se produjeron Specification/TaskList o S01 PENDING. El root modificó directamente el checkout y ejecutó pruebas. En `thread/start` la respuesta incluía el `AGENTS.md` del framework como fuente descubierta; en `turn/start` el `cwd` cambió al checkout objetivo, que no incluía ese archivo.

**Interpretación limitada:** la pérdida de efectividad de instrucciones ante el cambio de `cwd` es una hipótesis, no una causa experimentalmente demostrada. La política nativa `multiAgentMode: explicitRequestOnly` es una explicación alternativa pendiente de contraste.

## Decisión técnica

1. Preparar un `CODEX_HOME` exclusivo por run, fuera tanto del checkout objetivo como del repositorio del framework, en el almacenamiento privado del usuario. En el directorio de evidencia se conserva sólo el manifiesto no secreto.
2. Materializar desde el framework canónico:
   - `AGENTS.md` global íntegro con encabezado generado de resolución de rutas, sin modificar sus reglas de coordinación;
   - `config.toml` y `agents/*.toml`, conservando referencias y RoleProfiles;
   - `skills/<skill>/SKILL.md` y recursos auxiliares, según mecanismo global de Skills;
   - copia de **lectura** de los archivos del PIM, PSM y contrato declarados en `AGENTS.md`.
3. Iniciar el subproceso `codex app-server` con `CODEX_HOME` explícito, y usar el **mismo** `cwd` objetivo tanto en `thread/start` como en `turn/start`. No inyectar etapas ni selección de roles desde Python.
4. Mantener las evidencias primarias en `.framework/runs/<run_id>/`; registrar inventario y hashes del materializado, excluyendo credenciales.
5. Mantener intacto el checkout objetivo antes de iniciarse la actuación del agente. Los cambios de aplicación observados durante el turno son evidencia, no artefactos de instalación.
6. Autenticación por `OPENAI_API_KEY` disponible en entorno o copia **opt-in** de `auth.json` mediante `--auth-file`. No copiar automáticamente credenciales desde el home del usuario.

## Correspondencia PIM → PSM

El provisionador es infraestructura **PSM**: configura la superficie de instrucciones, Skills y herramientas para ejecutar el modelo. No es Agent, Handoff, Gate, ni coordinador y no altera el PIM Core-V1. `CODEX_HOME` no constituye memoria semántica o episódica persistente.

```text
Core-V1 canónico ── preparación técnica ──> CODEX_HOME privado del usuario/run
                                         ├─ AGENTS.md global
                                         ├─ config.toml + agents/
                                         ├─ skills/
                                         └─ core-v1-reference/
                                                   |
                 Codex App Server + cwd=checkout objetivo
                                                   |
                     Orchestrator → agentes nativos
                                                   |
                          captura pasiva JSON-RPC
```

## Límites, seguridad y amenazas a la validez

- **Descubrimiento no equivale a obediencia.** Debe auditarse `instructionSources`, disponibilidad de RoleProfiles/Skills, delegación nativa y comportamiento real.
- Los `AGENTS.md` o configuraciones específicas del checkout pueden introducir instrucciones de proyecto que deben inventariarse.
- El `CODEX_HOME` contiene información de sesión y, si se usa `--auth-file`, un `auth.json` **sensible**. El directorio `CODEX_HOME` permanece fuera del árbol de evidencias para evitar su inclusión accidental en ZIPs del run. No compartirlo ni publicarlo; eliminarlo tras preservar la evidencia necesaria.
- En Windows la protección del directorio y archivo de credenciales depende además de las ACL del usuario; no debe asumirse que `chmod` produce aislamiento suficiente.
- El snapshot de referencia no reemplaza una comprobación posterior de que el agente puede leer correctamente rutas absolutas.
- El éxito técnico del transporte no autoriza marcar ST/CHI/CA/CG/CC como cumplidas. La auditoría D22 y FeatureBench son evaluaciones independientes.
- La versión 0.166.0 de Codex debe comprobarse con el usuario local antes de declarar compatibilidad.

## Validación y condición de descarte

El smoke D23 debe verificar sucesivamente: entorno y hashes; fuentes de instrucciones; descubrimiento de especialistas/Skills; `spawnAgent` Decomposer; resultado y espera real; publicación declarada Specification/TaskList; S01 `PENDING` con referencias sin aprobación fabricada. No se debe avanzar a S02 ni a Pilot P0.

En caso de fallo, conservar las trazas y diferenciar fallas de configuración, autenticación, permisos, Skills, política de delegación o instrucción ineficaz. Tras análisis, evaluar opción B en otra decisión/rama; **nunca copiar automáticamente scaffolding al checkout durante una ejecución C fallida**.

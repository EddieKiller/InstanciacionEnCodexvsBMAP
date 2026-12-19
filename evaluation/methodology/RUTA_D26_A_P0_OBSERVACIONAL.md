# Ruta de D26 hacia P0 observacional — observación antes que conformidad

**Fecha:** 2026-11-18  
**Tipo:** plan operativo y metodológico **informativo**, no normativa nueva.  
**Estado:** PRE-P0; enmienda metodológica D21/D22 APROBADA por el investigador (2026-11-18); sin migración completa del ejecutor y sin P0 ejecutado.  
**Rama técnica de referencia:** `feature/codex_home_native_publication` (D26).  
**Criterios:** [D21](../../docs/decisions/D21_AGENT_LED_COORDINATION_PASSIVE_EVIDENCE.md), [D22](../../docs/decisions/D22_EVALUACION_CUALITATIVA_SIN_METRICAS_AGREGADAS.md), [protocolo cualitativo](PROTOCOLO_AUDITORIA_CUALITATIVA_CORE_V1.md), obligaciones v8 y PIM/PSM congelados. No modifica ninguno.

## 1. Objetivo de la evaluación

El objetivo no es conseguir que Orchestrator cumpla todas las reglas mediante
instrucciones ad hoc, ni producir una ejecución «perfecta». Consiste en
**ejecutar, observar, conservar y juzgar** la correspondencia entre el proceso
esperado y la actuación efectiva de una instanciación Codex de Core-V1.

Una desviación demostrada (por ejemplo, registro de Handoff con envelope
inválido, una transición inesperada, discrepancia de digest o Gate mal
serializado) es un resultado legítimo de auditoría **VIOLATED**, no
automáticamente un defecto de infraestructura que haya que corregir antes de
evaluar. No alterar retrospectivamente evidencia, puntuación ni criterios.
Una declaración `PENDING` no equivale a aprobación real.

**Distinción esencial:** el diseño PSM congela expectativas y la auditoría
señala su cumplimiento o incumplimiento. La congelación no obliga a codificar
un sistema prescriptivo que haga imposibles las desviaciones observadas.

## 2. Qué indica el smoke D26 S01

La auditoría comunicada del run `OBS-PUBLICATION-D26-20261118-01`
informa delegación `spawnAgent` + `wait`, publicación física de
Specification/TaskList y solicitud S01 PENDING, además de irregularidades de
digest, serialización, transiciones y timestamps. Estos hechos se registran
como resultados **del smoke exploratorio**, no como aprobación de P0 ni como
conformidad global. Cada atribución requiere sus refs primarias y un dictamen
por obligación; no trasladar mecánicamente conclusiones a futuras ejecuciones.

El commit local comunicado por el operador fue `1fbdfcb` con soporte
Windows `[windows].sandbox="unelevated"` y ACL heredadas para
RunWorkspace. El commit deberá estar versionado en la rama técnica y
corresponder al HEAD efectivo del siguiente run; no atribuir sus cambios a
un run anterior ejecutado con working tree modificado.

## 3. Decisiones imprescindibles antes de P0

### A. Enmienda metodológica aprobada; adaptación del ejecutor pendiente

**Bloqueo metodológico actual:** [RUNBOOK_P0 histórico](../featurebench/RUNBOOK_P0.md)
prescribe un control plane por etapas, Handoff/Gate estructurados y
métricas agregadas C_d/E_d; D21/D22 propone un Orchestrator nativo
autónomo y juicios cualitativos por obligación. Ambos protocolos **no
son equivalentes**.

La [enmienda pre-Pilot D21/D22](ENMIENDA_PREPILOT_METODO_CUALITATIVO_D22.md)
**fue aprobada expresamente el 2026-11-18**. La decisión está registrada,
pero **no implementa por sí sola** el runner observacional completo ni
sustituye los validadores heredados. Antes del primer P0 observacional
deben actualizarse el runbook, los criterios de salida, la ejecución,
los reportes y el archivado, sin exigir métricas agregadas ni sintetizar
Handoffs o Gates. Los criterios v8 y sus cuatro estados continúan siendo
el referente del dictamen y no se modifican para favorecer resultados.
Véase el [runbook de preparación observacional](../featurebench/RUNBOOK_P0_OBSERVACIONAL.md).

### B. Conservar la evidencia sin falsificar conformidad

Preservar en cada run una captura nativa `raw-appserver-events.jsonl`,
manifest/identidad, `CODEX_HOME` provenance **sin secretos**, resultados de
subagentes, `artifacts.jsonl`, `framework-events.jsonl`, archivos físicos
y sus SHA-256, estados de captura, y decisiones del HumanActor.
El auditable reporte D22 y las trazas derivadas se guardan **fuera** de
los originales, con enlaces a fuentes y contraevidencias.

La falta original de separación en D26 **se mitigó mediante D27**:
la raíz publicable `.framework/runs/<id>` está separada de
`.framework/observer-runs/<id>`. La protección fue comprobada en un
preflight acotado con checkout objetivo como `cwd`; no es una garantía
universal ni autoriza omitir controles del entorno real. No se agrega
coordinación Python ni materializador MCP.

### D27. Estado del aislamiento técnico de evidencia

La decisión [D27](../../docs/decisions/D27_OBSERVER_EVIDENCE_ISOLATION.md)
se implementó como una separación de raíces: `.framework/runs/<id>` contiene
publicación nativa y `.framework/observer-runs/<id>` contiene raw, manifest,
status y provisioning del observador. El `writable_root` solicitado por
CODEX_HOME es sólo la primera raíz.

El preflight nativo `D27-CAPABILITY-20261118-05`, con el checkout objetivo
como `cwd`, permitió escribir y leer en publicación y rechazó directamente la
creación de archivos en raw y en el control del observador. Una prueba
contraevidencial con el framework checkout como `cwd` sí permitió escribir
raw; por tanto, la protección depende de conservar la geometría real de D26 y
no de instrucciones textuales para el agente. Los runs históricos permanecen
intactos.

### C. Completar el recorrido nativo necesario para P0

El runner observacional actual de D21/D26 fue introducido como smoke de
**un turno hasta S01**, no como implementación demostrada de resumption
completa. Lo siguiente que falta demostrar, sin forzar los contenidos
semánticos del agente, es:

1. **S01 PENDING → decisión real de HumanActor → continuación
   de Orchestrator → S02 PENDING** con resultado auténtico de Architect y
   Explorer sólo si se activa; preservar IDs, revisiones y captura.
2. **S02 → decisión humana → Implementer/Verifier**, con ChangeSet
   reconstruible, TestSuite y ExecutionTrace reales; ciclos de feedback
   sólo cuando ocurran y sin fabricar FAIL/PASS.
3. **SecurityAuditor → S07/S08 PENDING → decisión humana** y
   cualquier remediación o reauditoría realmente solicitada; no atribuir
   aprobación ni cierre a la mera finalización de un turno.
4. **RUN_COMPLETED** sólo bajo las condiciones observadas que realmente
   lo permitan, sin synthesizar Gates o eventos después del run.
5. Evaluador **FeatureBench** externo: prediction del patch final exacto,
   digest, correspondencia con base SHA, oracle aislado de gold/test ocultos
   y reportes funcionales originales. Un resultado funcional válido FAIL
   sigue siendo resultado de investigación.

Un run detenido en un Gate por decisión humana ausente o rechazo real
puede ser evidencia válida de la trayectoria; no se inventa autorización
para forzar un flujo completo. El diseño del Pilot debe contemplar ese
desenlace de forma previa.

## 4. Secuencia recomendada de preparación

| Paso | Intervención | Qué se necesita demostrar | Política |
|---|---|---|---|
| 0 | Fijar y comprobar el HEAD real D27 y los digests de configuración antes del siguiente run | Working tree limpio, SHA y hashes de config | Reproducibilidad, sin sobrescribir histórico |
| 1 | **Aprobación metodológica D21/D22: realizada**. Pendiente migración de runbook/validadores y definición final de revisores | Protocolo formal aprobado; aplicación técnica aún pendiente | No ajustar criterios tras resultados |
| 2 | **Separación D27: implementada y verificada en preflight acotado**. Repetir control en siguiente entorno/run | Captura primaria no editable en condiciones operativas verificadas | Corregir instrumento, no comportamiento |
| 3 | Smoke nativo con **reanudación real de S01 hasta S02 PENDING** | Input/resultado auténtico, HumanActor real, mismo run y contexto | **Próximo hito funcional** |
| 4 | Smoke nativo de S02 a Verifier/SecurityAuditor y Gates reales | Trazabilidad de resultado/candidata + contingencias | Registrar violaciones, no repararlas posthoc |
| 5 | Integrar FeatureBench sanitizado/oracle + archivado observacional | Candidato exacto, digest y resultado externo verificables | Sin exponer secretos/gold |
| 6 | Preflight formal P0 sobre versión fija y entorno auténtico | Instrumentación y seguridad suficientes, casos y rúbrica predefinidos | No exige conformidad perfecta |
| 7 | Ejecutar P0 con evidencia completa, matriz D22 y resultado funcional | Ejecutabilidad, observabilidad, evaluación por obligación | Diagnosticar limitaciones antes de E1–E3 |
| 8 | Congelar baseline tras la decisión de salida P0 y preparar E1–E3 | SHA único y criterios reproducibles | No cambiar baseline por conveniencia |

La suficiencia del Pilot no equivale a `SATISFIED` en todas las
obligaciones. **No se acepta, sin embargo, una captura que impida decidir
las obligaciones esenciales por defecto puramente instrumental**, ni
aprobaciones ficticias, pérdidas de procedencia o fuga del oracle.

## 5. Regla de decisión para modificar o no modificar

| Observación | Respuesta adecuada |
|---|---|
| Handoff, Gate, orden, digest o schema no conforme, con evidencia completa | Conservar, clasificar `VIOLATED`, explicar y no auto-correctar |
| Semántica de un agente insuficientemente observable pese a captura real completa | `NOT_OBSERVABLE` con explicación, no inventar atributos |
| Capture raw alterable, perdida o incompleta por el harness | Corregir instrumentación/seguridad y repetir **un nuevo** run |
| El sandbox impide ejecutar herramientas nativas | Resolver permisos mínimos del entorno sin ampliar indiscriminadamente |
| Faltan rutas de reanudación / decisiones humanas auténticas | Implementar interfaz de continuación, no un coordinador Python |
| Un test/FeatureBench detecta fallo funcional | Conservar FAIL real; no reescribir resultado del experimento |
| Solicitud de S01 o S02 sin aprobación | Mantener PENDING y detener ruta normal |

Esta tabla es una pauta de **tratamiento metodológico**, no un nuevo
conjunto de estados de conformidad ni una excepción al PIM/PSM.

## D28 alcanzado y siguiente incremento

El smoke `D28-SMOKE-20261118-03` demostró la continuación auténtica
`S01 PENDING → HumanActor APPROVED → segundo turno del mismo root → S02
PENDING`, conservando la separación D27. La decisión, los digests revisados,
los IDs de root/turn y los resultados nativos están documentados en
[D28](../../docs/decisions/D28_NATIVE_ORCHESTRATOR_RESUMPTION.md).

El resultado no habilita P0: la evidencia conserva desviaciones semánticas y
la trayectoria posterior S02 → Verifier/SecurityAuditor → S07/S08 todavía no
está implementada ni demostrada.

El siguiente incremento debe cubrir:

## 6. Entregables mínimos del próximo incremento

- Diseño de **reanudación nativa** desde `GATE_REQUESTED S01 PENDING`,
  preservando autonomía del root y sin que Python elija el siguiente rol.
- Mecanismo **atribuible** para que el HumanActor decida/aporte feedback,
  con revisión de los Artifacts exactos y posibilidad legítima de rechazo.
- Captura íntegra y controlada de la transición entre sesiones/turnos,
  compatible con `CODEX_HOME` aislado y `max_concurrent_threads_per_session=1`.
- Prueba live con nuevo run ID que termine en **S02 PENDING**, o
  evidencia de por qué no pudo hacerlo; auditoría cualitativa por obligación.
- Rúbrica y revisión de enmienda formal preparadas para promoción a P0.

**No construir todavía una ejecución P0 sobre el runner legacy por
conveniencia ni llamar «P0 observacional» a un S01 exploratorio.**

## 7. Preservación y reporte

Después de **cada run**: preservar evidencia original, estado del
checkout, hash de datos, versión, captura y resumen de incidentes.
No es obligatorio cargar a una conversación todos los bundles
exploratorios: sí lo es disponer de ellos para auditar y aportar un
informe mínimo con refs. Antes del P0, verificar un bundle íntegro;
desde P0, auditar y archivar la evidencia completa por run formal.

Las salidas de juicio se almacenan en archivo de evaluación separado,
con las categorías normativas `SATISFIED`, `VIOLATED`,
`NOT_OBSERVABLE`, `NOT_APPLICABLE`, sin indicadores agregados de
conformidad ni correcciones retroactivas.

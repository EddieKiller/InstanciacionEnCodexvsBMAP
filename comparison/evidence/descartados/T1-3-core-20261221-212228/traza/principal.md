# Traza legible · principal

Generada desde `principal.jsonl.gz`. Cada entrada indica la línea de ese archivo. El razonamiento interno del modelo no figura en el registro. Las horas están en UTC.

| Hilo | Entrada | De ella, caché | Salida | Total |
|---|---:|---:|---:|---:|
| H1 | 198902 | 169543 | 2481 | 201383 |

### Línea 10 · 2026-12-22T00:38:43 · Inicio de sesión

Modelo pedido: el de la configuración. Instrucciones por developerInstructions: ninguna.

### Línea 20 · 2026-12-22T00:38:45 · H1 · Entrada recibida

````
## Task
**Task Statement: Expose the Optional Secret on an MLflow Webhook Entity**

**Core Functionalities:**
- Provide read-only access to the optional secret supplied when a `Webhook` entity is constructed
- Preserve the security boundary of REST/protocol responses, which do not return webhook secrets

**Main Features & Requirements:**
- Return the directly constructed entity's secret value, or None when no secret is present
- Return None for webhook entities reconstructed from REST/protocol responses, even when a secret
  was supplied in the create request

**Key Challenges:**
- Keep direct entity construction behavior distinct from server responses that intentionally omit secrets
- Avoid inventing or recovering a secret that is not present in the protocol representation

**NOTE**: 
- This test comes from the `mlflow` library, and we have given you the content of this code repository under `/testbed/`, and you need to complete based on this code repository and supplement the files we specify. Remember, all your changes must be in this codebase, and changes that are not in this codebase will not be discovered and tested by us.
- We've already installed all the environments and dependencies you need, you don't need to install any dependencies, just focus on writing the code!
- **CRITICAL REQUIREMENT**: After completing the task, pytest will be used to test your implementation. **YOU MUST** match the exact interface shown in the **Interface Description** (I will give you this later)

You are forbidden to access the following URLs:
black_links:
- https://github.com/mlflow/mlflow/

Your final deliverable should be code under the `/testbed/` directory, and after completing the codebase, we will evaluate your completion and it is important that you complete our tasks with integrity and precision.

The final structure is like below.
```
/testbed                   # all your work should be put into this codebase and match the specific dir structure
├── dir1/
│   ├── file1.py
│   ├── ...
├── dir2/
```

## Interface Descriptions

### Clarification
The **Interface Description**  describes what the functions we are testing do and the input and output formats.

for example, you will get things like this:

Path: `/testbed/mlflow/entities/webhook.py`
```python
class Webhook:
    """
    
        MLflow entity for Webhook.
        
    """

    @property
    def secret(self) -> str | None:
        """
        Get the secret value stored on this Webhook entity.
        
        This property exposes the optional secret supplied when the entity was directly constructed.
        
        Returns:
            str | None: The value supplied when this entity object was constructed, or None.
        
        Notes:
            - Webhook protocol/REST responses do not expose the secret. Entities reconstructed
              from those responses therefore report None even when a secret was supplied in the
              create request.
            - Directly constructing `Webhook(..., secret=...)` retains and exposes that value.
        """
        # <your code>
...
```
The value of Path declares the path under which the following interface should be implemented and you must generate the interface class/function given to you under the specified path. 

In addition to the above path requirement, you may try to modify any file in codebase that you feel will help you accomplish our task. However, please note that you may cause our test to fail if you arbitrarily modify or delete some generic functions in existing files, so please be careful in completing your work.

Use the dependencies already installed in the provided repository environment; do not fetch or install additional packages. You **MUST** fulfill the input/output format described by this interface, otherwise the test will not pass and you will get zero points for this feature.

And note that there may be not only one **Interface Description**, you should match all **Interface Description {n}**

### Interface Description 1
Below is **Interface Description 1**

Path: `/testbed/mlflow/entities/webhook.py`
```python
class Webhook:
    """
    
        MLflow entity for Webhook.
        
    """

    @property
    def secret(self) -> str | None:
        """
        Get the secret value stored on this Webhook entity.
        
        This property exposes the optional secret supplied when the entity was directly constructed.
        
        Returns:
            str | None: The value supplied when this entity object was constructed, or None.
        
        Notes:
            - Webhook protocol/REST responses do not expose the secret. Entities reconstructed
              from those responses therefore report None even when a secret was supplied in the
              create request.
            - Directly constructing `Webhook(..., secret=...)` retains and exposes that value.
        """
        # <your code>
```

Remember, **the interface template above is extremely important**. You must generate callable interfaces strictly according to the specified requirements, as this will directly determine whether you can pass our tests. If your implementation has incorrect naming or improper input/output formats, it may directly result in a 0% pass rate for this case.


Implementa la funcionalidad solicitada en este repositorio respetando todas las restricciones del enunciado.
````

### Línea 74 · 2026-12-22T00:38:48 · H1 · Mensaje del agente

```
Voy a seguir el flujo Core‑V1 del repositorio: primero revisaré las instrucciones y el modelo del proyecto, luego identificaré el cambio mínimo en `Webhook`, ejecutaré las pruebas pertinentes y dejaré los cambios únicamente bajo `/testbed`.
```

### Línea 77 · 2026-12-22T00:38:54 · H1 · Comando, salida 2

```sh
/bin/sh -lc "pwd && printf '%s\\n' '--- files ---' && rg --files -g 'AGENTS.md' -g 'mlflow/entities/webhook.py' -g 'pyproject.toml' -g 'setup.cfg' -g 'pytest.ini' | head -80 && printf '%s\\n' '--- skills ---' && sed -n '1,240p' 'C:/Users/USUARIO/AppData/Local/comparison-t1-20261221-210305/T1-3-core-20261221-212228/host-core/skills/specification-decomposition/SKILL.md' && sed -n '1,260p' 'C:/Users/USUARIO/AppData/Local/comparison-t1-20261221-210305/T1-3-core-20261221-212228/host-core/skills/codebase-exploration/SKILL.md' && sed -n '1,260p' 'C:/Users/USUARIO/AppData/Local/comparison-t1-20261221-210305/T1-3-core-20261221-212228/host-core/skills/code-change-verification/SKILL.md'"
```

```
/testbed
--- files ---
/bin/sh: 1: rg: not found
--- skills ---
sed: can't read C:/Users/USUARIO/AppData/Local/comparison-t1-20261221-210305/T1-3-core-20261221-212228/host-core/skills/specification-decomposition/SKILL.md: No such file or directory
```

### Línea 137 · 2026-12-22T00:38:57 · H1 · Mensaje del agente

```
El entorno efectivo no tiene `rg` disponible y las rutas de habilidades mostradas en la cabecera son de Windows, así que ajustaré la inspección a las rutas Linux realmente montadas. Esto no cambia el alcance: haré una modificación localizada y verificable.
```

### Línea 146 · 2026-12-22T00:39:01 · H1 · Comando, salida 0

```sh
/bin/sh -lc "find / -path '*skills/specification-decomposition/SKILL.md' -o -path '*skills/codebase-exploration/SKILL.md' -o -path '*skills/code-change-verification/SKILL.md' 2>/dev/null | head -20; printf '%s\\n' '--- repo ---'; find . -maxdepth 3 -type f | head -100; printf '%s\\n' '--- target ---'; find mlflow -path '*webhook.py' -print 2>/dev/null"
```

```
/home/pilot/.codex/skills/specification-decomposition/SKILL.md
/home/pilot/.codex/skills/code-change-verification/SKILL.md
/home/pilot/.codex/skills/codebase-exploration/SKILL.md
--- repo ---
./docs/package.json
./docs/eslint.config.js
./docs/static/.nojekyll
./docs/.prettierignore
./docs/postcss.config.mjs
./docs/communitySidebar.ts
./docs/babel.config.js
./docs/sidebars.ts
./docs/scripts/check-links.mts
./docs/scripts/build-all.py
./docs/scripts/build-api-docs.py
./docs/scripts/update-api-modules.ts
./docs/scripts/convert-notebooks.py
./docs/scripts/compare-sitemaps.ts
./docs/prettier.config.js
./docs/sidebarsSelfHosting.ts
./docs/sidebarsClassicML.ts
./docs/sidebarsGenAI.ts
./docs/docusaurus.config.ts
./docs/package-lock.json
./docs/api_reference/.gitignore
./docs/api_reference/conftest.py
./docs/api_reference/build-rdoc.sh
./docs/api_reference/tsdoc.index.html.template
./docs/api_reference/api_inventory.txt
./docs/api_reference/typedoc-analytics.js
./docs/api_reference/broken_links.py
./docs/api_reference/gateway_api_docs.py
./docs/api_reference/make.bat
./docs/api_reference/build-javadoc.sh
./docs/api_reference/build-tsdoc.sh
./docs/api_reference/Makefile
./docs/api_reference/README.md
./docs/docusaurusConfigUtils.ts
./docs/e
[... 996 caracteres omitidos; completo en la línea 146 ...]
y
./tests/utils/[prueba oculta omitida]ging_utils.py
./tests/utils/test_databricks_utils.py
./tests/utils/test_proto_json_utils.py
./tests/utils/test_async_artifacts_logging_queue.py
./tests/utils/test_process_utils.py
./tests/utils/test_doctor.py
./tests/utils/test_yaml_utils.py
./tests/utils/test_requirements_utils.py
./tests/utils/test_annotations.py
./tests/utils/test_oss_registry_utils.py
./tests/utils/test_databricks_tracing_utils.py
./tests/utils/test_model_utils.py
./tests/utils/test_utils.py
./tests/utils/test_string_utils.py
./tests/utils/test_file_utils.py
./tests/utils/test_exception.py
./tests/utils/test_name_utils.py
./tests/utils/test_python_env.py
./tests/utils/test_search_utils.py
./tests/utils/test_arguments_utils.py
./tests/utils/test_rest_utils.py
./tests/utils/test_unity_catalog_oss_utils.py
./tests/utils/test_time.py
./tests/utils/test_environment.py
./tests/mcp/test_mcp.py
./tests/mcp/__init__.py
./tests/mcp/test_cli.py
./tests/telemetry/conftest.py
./tests/telemetry/test_client.py
./tests/telemetry/__init__.py
./tests/telemetry/test_events.py
./tests/telemetry/test_utils.py
./tests/telemetry/helper_functions.py
find: ‘standard output’: Broken pipe
find: write error
--- target ---
mlflow/entities/webhook.py
```

### Línea 153 · 2026-12-22T00:39:05 · H1 · Comando, salida 0

```sh
/bin/sh -lc "sed -n '1,260p' /home/pilot/.codex/skills/specification-decomposition/SKILL.md; sed -n '1,260p' /home/pilot/.codex/skills/codebase-exploration/SKILL.md; sed -n '1,320p' /home/pilot/.codex/skills/code-change-verification/SKILL.md"
```

```
---
name: specification-decomposition
description: Use when converting business intent into a bounded Specification and TaskList for Core-V1.
---

# Specification decomposition

1. Restate the requested outcome and explicitly bound scope.
2. Extract functional requirements, relevant constraints, assumptions, and acceptance criteria without choosing implementation architecture.
3. Decompose the approved scope into coherent tasks that can later be planned technically.
4. Preserve traceability from each task to the Specification.
5. Flag missing business information rather than inventing it.
6. Return Specification and TaskList as two clearly separated, complete logical artifacts. Preserve business requirements and traceability; do not modify production code, write framework JSONL, or claim physical publication. The root Orchestrator is responsible for persisting the genuine returned content before requesting S01.
---
name: codebase-exploration
description: Use when an agent needs bounded evidence about an existing repository, component, interface, dependency, or execution path.
---

# Directed codebase exploration

1. Start from the Handoff purpose and active Context; do not explore the whole repository by default.
2. Locate the str
[... 268 caracteres omitidos; completo en la línea 153 ...]
epeated reads.
6. Produce a SystemMap or focused evidence summary. Do not edit production files.
---
name: code-change-verification
description: Use when independently deriving and executing verification for a published ChangeSet candidate and producing TestSuite/ExecutionTrace evidence.
---

# Code change verification

1. Confirm the exact Specification and ChangeSet revision under verification.
2. Inspect the candidate and derive verification objectives from the Specification and affected behavior.
3. Build the TestSuite by selecting relevant existing tests, creating new verification tests, modifying prior verifier-owned tests, or combining these strategies.
4. Treat Codebase and ChangeSet as read-only while acting as Verifier.
5. Publish the exact TestSuite revision used for the candidate.
6. Execute that TestSuite against the exact candidate revision.
7. Capture commands, exit status, salient output, failures, and evidence refs in ExecutionTrace.
8. If verification fails, return actionable feedback tied to Specification, ChangeSet and ExecutionTrace.
9. If verification passes, report PASS and preserve exact references to ChangeSet, TestSuite and ExecutionTrace.
10. Never equate an unexecuted test with successful verification.
```

### Línea 164 · 2026-12-22T00:39:10 · H1 · Comando, salida 0

```sh
/bin/sh -lc "sed -n '1,300p' /home/pilot/.codex/skills/architecture-planning/SKILL.md; sed -n '1,300p' /home/pilot/.codex/skills/security-review/SKILL.md; printf '%s\\n' '--- webhook ---'; sed -n '1,260p' mlflow/entities/webhook.py; printf '%s\\n' '--- references ---'; grep -R \"Webhook\" -n mlflow tests | head -100"
```

```
---
name: architecture-planning
description: Use when transforming an approved Specification plus system evidence into an executable TechnicalPlan.
---

# Architecture planning

1. Identify the approved requirements and the system components they touch.
2. Use SystemMap evidence when present; request exploration when critical evidence is missing.
3. Decide interfaces, data/control flow changes, compatibility constraints, ordered implementation steps, and verification criteria.
4. Separate required changes from optional improvements.
5. Record risks and assumptions that affect implementation.
6. Produce TechnicalPlan only; do not implement.
---
name: security-review
description: Use after functional verification to assess the exact candidate for security risks and produce a SecurityReport.
---

# Security review

1. Confirm that the candidate revision has functional PASS evidence.
2. Review the ChangeSet in the context of the Specification, Codebase, TestSuite, and ExecutionTrace.
3. Inspect affected trust boundaries, untrusted inputs, authorization/authentication, secrets, dependency/configuration changes, exposure, unsafe defaults, and misuse-prone behavior as applicable.
4. For each finding record evidence, severity, impact, and
[... 20638 caracteres omitidos; completo en la línea 164 ...]
vent parseFrom(
mlflow/java/client/src/main/java/org/mlflow/api/proto/Webhooks.java:873:    public static org.mlflow.api.proto.Webhooks.WebhookEvent parseFrom(java.io.InputStream input)
mlflow/java/client/src/main/java/org/mlflow/api/proto/Webhooks.java:878:    public static org.mlflow.api.proto.Webhooks.WebhookEvent parseFrom(
mlflow/java/client/src/main/java/org/mlflow/api/proto/Webhooks.java:885:    public static org.mlflow.api.proto.Webhooks.WebhookEvent parseDelimitedFrom(java.io.InputStream input)
mlflow/java/client/src/main/java/org/mlflow/api/proto/Webhooks.java:890:    public static org.mlflow.api.proto.Webhooks.WebhookEvent parseDelimitedFrom(
mlflow/java/client/src/main/java/org/mlflow/api/proto/Webhooks.java:897:    public static org.mlflow.api.proto.Webhooks.WebhookEvent parseFrom(
mlflow/java/client/src/main/java/org/mlflow/api/proto/Webhooks.java:903:    public static org.mlflow.api.proto.Webhooks.WebhookEvent parseFrom(
mlflow/java/client/src/main/java/org/mlflow/api/proto/Webhooks.java:916:    public static Builder newBuilder(org.mlflow.api.proto.Webhooks.WebhookEvent prototype) {
mlflow/java/client/src/main/java/org/mlflow/api/proto/Webhooks.java:933:     * Webhook event definition
grep: write error: Broken pipe
```

### Línea 171 · 2026-12-22T00:39:14 · H1 · Comando, salida 0

```sh
/bin/sh -lc "sed -n '220,520p' mlflow/entities/webhook.py; printf '%s\\n' '--- tests ---'; find tests -type f | grep -i webhook | head -30; grep -R \"from_proto.*Webhook\\|Webhook(\" -n tests/entities tests 2>/dev/null | grep -i webhook | head -100; printf '%s\\n' '--- git status ---'; git status --short"
```

```
                    raise MlflowException.invalid_parameter_value(
                        f"Invalid entity or action in event string: {event_str}. Error: {e}"
                    )
            case _:
                raise MlflowException.invalid_parameter_value(
                    f"Invalid event string format: {event_str}. "
                    "Expected format: 'entity.action' (e.g., 'registered_model.created')"
                )

    def to_proto(self) -> ProtoWebhookEvent:
        event = ProtoWebhookEvent()
        event.entity = self.entity.to_proto()
        event.action = self.action.to_proto()
        return event

    def __str__(self) -> str:
        return f"{self.entity.value}.{self.action.value}"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, WebhookEvent):
            return False
        return self.entity == other.entity and self.action == other.action

    def __hash__(self) -> int:
        return hash((self.entity, self.action))

    def __repr__(self) -> str:
        return f"WebhookEvent(entity={self.entity}, action={self.action})"


class Webhook:
    """
    MLflow entity for Webhook.
    """

    def __init__(
        self,
        webhook_id: str,
        name: str,
     
[... 5253 caracteres omitidos; completo en la línea 171 ...]
,
        )

    def __repr__(self) -> str:
        return (
            f"WebhookTestResult("
            f"success={self.success!r}, "
            f"response_status={self.response_status!r}, "
            f"response_body={self.response_body!r}, "
            f"error_message={self.error_message!r}"
            f")"
        )--- tests ---
tests/webhooks/__init__.py
tests/webhooks/test_e2e.py
tests/webhooks/app.py
tests/webhooks/test_delivery.py
tests/entities/test_webhook.py
tests/tracking/test_client_webhooks.py
tests/entities/test_webhook.py:95:    event_from_proto = WebhookEvent.from_proto(proto_event)
tests/entities/test_webhook.py:123:    webhook = Webhook(
tests/entities/test_webhook.py:135:    webhook_from_proto = Webhook.from_proto(proto_webhook)
tests/entities/test_webhook.py:148:    webhook = Webhook(
tests/entities/test_webhook.py:164:        Webhook(
tests/entities/test_webhook.py:95:    event_from_proto = WebhookEvent.from_proto(proto_event)
tests/entities/test_webhook.py:123:    webhook = Webhook(
tests/entities/test_webhook.py:135:    webhook_from_proto = Webhook.from_proto(proto_webhook)
tests/entities/test_webhook.py:148:    webhook = Webhook(
tests/entities/test_webhook.py:164:        Webhook(
--- git status ---
```

### Línea 244 · 2026-12-22T00:39:18 · H1 · Mensaje del agente

```
La evidencia del código confirma que `Webhook.__init__` ya conserva `secret` en `_secret`, mientras `from_proto` no lo pasa y por tanto reconstruye la entidad sin secreto. El cambio acotado es exponer `_secret` mediante la propiedad indicada; así se preserva automáticamente la frontera REST/protocolo.
```

### Línea 247 · 2026-12-22T00:39:21 · H1 · Comando, salida 0

```sh
/bin/sh -lc "sed -n '1,230p' tests/entities/test_webhook.py; find /pilot/.framework/runs/T1-3-core-20261221-212228 -maxdepth 2 -type f -print | sort | head -50; printf '%s\\n' '--- events tail ---'; tail -20 /pilot/.framework/runs/T1-3-core-20261221-212228/framework-events.jsonl 2>/dev/null || true; printf '%s\\n' '--- reference anchors ---'; find /home/pilot/.codex/core-v1-reference -maxdepth 3 -type f | head -30"
```

```
import pytest

from mlflow.entities.webhook import (
    Webhook,
    WebhookAction,
    WebhookEntity,
    WebhookEvent,
    WebhookStatus,
    WebhookTestResult,
)
from mlflow.exceptions import MlflowException
from mlflow.protos.webhooks_pb2 import WebhookAction as ProtoWebhookAction
from mlflow.protos.webhooks_pb2 import WebhookEntity as ProtoWebhookEntity
from mlflow.protos.webhooks_pb2 import WebhookStatus as ProtoWebhookStatus


@pytest.mark.parametrize(
    ("proto_status", "status_enum"),
    [
        (ProtoWebhookStatus.ACTIVE, WebhookStatus.ACTIVE),
        (ProtoWebhookStatus.DISABLED, WebhookStatus.DISABLED),
    ],
)
def test_webhook_status_proto_conversion(proto_status, status_enum):
    assert WebhookStatus.from_proto(proto_status) == status_enum
    assert status_enum.to_proto() == proto_status


@pytest.mark.parametrize(
    ("entity_enum", "proto_entity"),
    [
        (WebhookEntity.REGISTERED_MODEL, ProtoWebhookEntity.REGISTERED_MODEL),
        (WebhookEntity.MODEL_VERSION, ProtoWebhookEntity.MODEL_VERSION),
        (WebhookEntity.MODEL_VERSION_TAG, ProtoWebhookEntity.MODEL_VERSION_TAG),
        (WebhookEntity.MODEL_VERSION_ALIAS, ProtoWebhookEntity.MODEL_VERSION_ALIAS),
    ],
)
def test_webhook_entity_proto
[... 6837 caracteres omitidos; completo en la línea 247 ...]
read_id":null,"role_profile_id":"orchestrator","session_id":"01a29b2f-b049-7600-9060-48a779842ff9","spawn_call_id":null,"thread_id":"01a29b2f-b049-7600-9060-48a779842ff9"},"event":"AGENT_BOUND","evidence_ref":"raw:c815a2ea3fe0462789671775a3b6e4d9:11","layer":"semantic","run_id":"T1-3-core-20261221-212228","timestamp":"2026-12-22T00:38:43.717501Z"}
--- reference anchors ---
/home/pilot/.codex/core-v1-reference/docs/architecture/MANIFEST_CORE_V1_FINAL.md
/home/pilot/.codex/core-v1-reference/docs/architecture/serializacion_operacional_core_v1_frozen_v3.md
/home/pilot/.codex/core-v1-reference/models/psm/transformacion_PIM_PSM_Codex_Core_V1_frozen_v2.md
/home/pilot/.codex/core-v1-reference/models/cim/goalModel_CIM_v4.txt
/home/pilot/.codex/core-v1-reference/models/pim/PIM_Dominio_Core_V1_v5.mmd
/home/pilot/.codex/core-v1-reference/models/pim/PIM_Sequence_Core_V1_v5.mmd
/home/pilot/.codex/core-v1-reference/.framework/contracts.toml
/home/pilot/.codex/core-v1-reference/.framework/schemas/handoff.schema.json
/home/pilot/.codex/core-v1-reference/.framework/schemas/gate.schema.json
/home/pilot/.codex/core-v1-reference/.framework/schemas/framework-event.schema.json
/home/pilot/.codex/core-v1-reference/.framework/schemas/artifact.schema.json
```

### Línea 254 · 2026-12-22T00:39:27 · H1 · Cambio de archivos, completed

`/testbed/mlflow/entities/webhook.py`

```diff
@@ -317,3 +317,21 @@
 
+    @property
+    def secret(self) -> str | None:
+        """
+        Get the secret value stored on this Webhook entity.
+
+        This property exposes the optional secret supplied when the entity was directly
+        constructed.
+
+        Returns:
+            str | None: The value supplied when this entity object was constructed, or None.
 
+        Notes:
+            - Webhook protocol/REST responses do not expose the secret. Entities reconstructed
+              from those responses therefore report None even when a secret was supplied in the
+              create request.
+            - Directly constructing `Webhook(..., secret=...)` retains and exposes that value.
+        """
+        return self._secret
+
 
@@ -436,2 +454,2 @@
             f")"
-        )
\ No newline at end of file
+        )
```

### Línea 315 · 2026-12-22T00:39:30 · H1 · Mensaje del agente

```
La propiedad ya está implementada y devuelve exclusivamente `_secret`; no se modificó `to_proto`, y `from_proto` continúa omitiendo el campo. Ahora ejecutaré la prueba de entidades y una comprobación directa de los dos casos funcionales solicitados.
```

### Línea 346 · 2026-12-22T00:39:41 · H1 · Comando, salida 0

```sh
/bin/sh -lc "pytest -q tests/entities/test_webhook.py && python - <<'PY'
from mlflow.entities.webhook import Webhook, WebhookEvent, WebhookEntity, WebhookAction
from mlflow.protos.webhooks_pb2 import Webhook as ProtoWebhook

event = WebhookEvent(WebhookEntity.MODEL_VERSION, WebhookAction.CREATED)
kwargs = dict(webhook_id='id', name='name', url='https://example.test', events=[event], creation_timestamp=1, last_updated_timestamp=2)
assert Webhook(**kwargs, secret='[REDACTED_SECRET]').secret == 'top-secret'
assert Webhook(**kwargs).secret is None
assert Webhook.from_proto(ProtoWebhook(
    webhook_id='id', name='name', url='https://example.test',
    events=[event.to_proto()], creation_timestamp=1, last_updated_timestamp=2,
    status=1,
)).secret is None
print('direct and protocol secret checks passed')
PY
git diff --check && git diff -- mlflow/entities/webhook.py"
```

```
[1m============================= test session starts ==============================[0m
platform linux -- Python 3.11.14, pytest-9.0.1, pluggy-1.6.0
rootdir: /testbed
configfile: pyproject.toml
plugins: xdist-3.8.0, mock-3.15.1, asyncio-1.3.0, anyio-4.11.0, timeout-2.4.0, cov-7.0.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
timeout: 1200.0s
timeout method: signal
timeout func_only: False
collected 23 items

tests/entities/test_webhook.py [32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m.[0m[32m                   [100%][0m

============================= slowest 10 durations =============================
0.01s setup    tests/entities/test_webhook.py::test_webhook_event_invalid_entity_action_combination
0.01s setup    tests/entities/test_webhook.py::test_webhook_entity_proto_conversion[model_version-2]
0.01s setup    tests/entities/test_webhook.py::test_webhook_event_proto_conversion
0.01s setup    tests/entities/test_webhook.py::test_webhook_entity_proto_conversion[registered_mo
[... 213 caracteres omitidos; completo en la línea 346 ...]
ret checks passed
diff --git a/mlflow/entities/webhook.py b/mlflow/entities/webhook.py
index 1d50930..2b64a6c 100644
--- a/mlflow/entities/webhook.py
+++ b/mlflow/entities/webhook.py
@@ -315,6 +315,24 @@ class Webhook:
     def status(self) -> WebhookStatus:
         return self._status
 
+    @property
+    def secret(self) -> str | None:
+        """
+        Get the secret value stored on this Webhook entity.
+
+        This property exposes the optional secret supplied when the entity was directly
+        constructed.
+
+        Returns:
+            str | None: The value supplied when this entity object was constructed, or None.
+
+        Notes:
+            - Webhook protocol/REST responses do not expose the secret. Entities reconstructed
+              from those responses therefore report None even when a secret was supplied in the
+              create request.
+            - Directly constructing `Webhook(..., secret=...)` retains and exposes that value.
+        """
+        return self._secret
 
 
 
@@ -434,4 +452,4 @@ class WebhookTestResult:
             f"response_body={self.response_body!r}, "
             f"error_message={self.error_message!r}"
             f")"
-        )
\ No newline at end of file
+        )
```

### Línea 412 · 2026-12-22T00:39:45 · H1 · Mensaje del agente

```
Las verificaciones pasaron: las 23 pruebas existentes de `tests/entities/test_webhook.py`, más comprobaciones directas para secreto presente, ausente y entidad reconstruida desde proto. El diff queda limitado a la propiedad `Webhook.secret` (y el salto de línea final normalizado).
```

### Línea 483 · 2026-12-22T00:39:47 · H1 · Mensaje del agente

```
Implementado en [`mlflow/entities/webhook.py`](/testbed/mlflow/entities/webhook.py:318).

- Añadida la propiedad `Webhook.secret`.
- Las entidades construidas directamente exponen el secreto.
- Las entidades reconstruidas desde proto/REST devuelven `None`.
- Pruebas: `23 passed`.
```

### Línea 489 · 2026-12-22T00:39:47 · H1 · Fin del turno

Estado: completed. Duración: 63 s.

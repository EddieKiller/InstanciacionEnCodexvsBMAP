# Traza legible · revision

Generada desde `revision.jsonl.gz`. Cada entrada indica la línea de ese archivo. El razonamiento interno del modelo no figura en el registro. Las horas están en UTC.

| Hilo | Entrada | De ella, caché | Salida | Total |
|---|---:|---:|---:|---:|
| H1 | 65050 | 43498 | 873 | 65923 |

### Línea 9 · 2026-12-22T00:25:37 · Inicio de sesión

Modelo pedido: el de la configuración. Instrucciones por developerInstructions: ninguna.

### Línea 20 · 2026-12-22T00:25:41 · H1 · Entrada recibida

````
Read the plan below — it holds the acceptance criteria and intent — and review the unified diff below. Read any AGENTS.md, CLAUDE.md, or equivalent instruction files at the repository root and in directories touched by the diff before reviewing. Review by inspection only: do not modify code, run builds or tests, invoke skills, or spawn subagents. Report unmet requirements, broken rules, and bugs as a Markdown list of findings only; do not assign severity or ranking. Each finding must identify the location, explain what goes wrong, and cite evidence from surrounding code.

## Plan

```markdown
---
title: 'Expose the optional secret on an MLflow Webhook entity'
type: feature
ticket: ''
created: '2026-12-21'
status: in-review
baseline_revision: '3606af5'
route: oneshot
route_source: auto
risk: low
review: quick
review_source: pinned
lenses_ran: []
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** `Webhook` accepts an optional secret but does not expose it through the entity interface, while protocol/REST responses intentionally omit secrets.

**Approach:** Add a read-only `secret` property backed by the value retained during direct construction. Keep `from_proto` from supplying a secret so reconstructed entities continue to report `None`.

</frozen-after-approval>

## Implementation Notes

The existing constructor already stores `secret` in `_secret`, and `Webhook.from_proto` omits that argument. The implementation is therefore a single read-only property in `mlflow/entities/webhook.py`; no protocol fields or serialization behavior should change.

## Verification

**Commands:**
- `pytest -q tests/entities/test_webhook.py` -- expected: all webhook entity tests pass.
```

## Unified diff

```diff
diff --git a/mlflow/entities/webhook.py b/mlflow/entities/webhook.py
@@
     def status(self) -> WebhookStatus:
         return self._status
 
+    @property
+    def secret(self) -> str | None:
+        """
+        Get the secret value stored on this Webhook entity.
+
+        Returns:
+            The value supplied when this entity object was constructed, or None.
+        """
+        return self._secret

```
````

### Línea 46 · 2026-12-22T00:25:43 · H1 · Mensaje del agente

```
I’ll inspect the repository instructions and the surrounding webhook entity code, then compare the diff directly against the plan.
```

### Línea 49 · 2026-12-22T00:25:46 · H1 · Comando, salida 0

```sh
/bin/sh -lc "pwd; rg --files -g 'AGENTS.md' -g 'CLAUDE.md' -g '*INSTRUCTIONS*' -g 'mlflow/entities/webhook.py' -g 'tests/entities/test_webhook.py' -g 'pyproject.toml' -g 'setup.cfg' -g 'tox.ini' | sort; sed -n '1,240p' mlflow/entities/webhook.py; if [ -f AGENTS.md ]; then sed -n '1,240p' AGENTS.md; fi; if [ -f CLAUDE.md ]; then sed -n '1,240p' CLAUDE.md; fi"
```

````
/testbed
/bin/sh: 1: rg: not found
from enum import Enum
from typing import Literal, TypeAlias

from typing_extensions import Self

from mlflow.exceptions import MlflowException
from mlflow.protos.webhooks_pb2 import Webhook as ProtoWebhook
from mlflow.protos.webhooks_pb2 import WebhookAction as ProtoWebhookAction
from mlflow.protos.webhooks_pb2 import WebhookEntity as ProtoWebhookEntity
from mlflow.protos.webhooks_pb2 import WebhookEvent as ProtoWebhookEvent
from mlflow.protos.webhooks_pb2 import WebhookStatus as ProtoWebhookStatus
from mlflow.protos.webhooks_pb2 import WebhookTestResult as ProtoWebhookTestResult


class WebhookStatus(str, Enum):
    ACTIVE = "ACTIVE"
    DISABLED = "DISABLED"

    def __str__(self) -> str:
        return self.value

    @classmethod
    def from_proto(cls, proto: int) -> Self:
        proto_name = ProtoWebhookStatus.Name(proto)
        try:
            return cls(proto_name)
        except ValueError:
            raise ValueError(f"Unknown proto status: {proto_name}")

    def to_proto(self) -> int:
        return ProtoWebhookStatus.Value(self.value)

    def is_active(self) -> bool:
        return self == WebhookStatus.ACTIVE


class WebhookEntity(str, Enum):
    REGISTERED_MODEL = "registered_
[... 12261 caracteres omitidos; completo en la línea 49 ...]
-s flag
# git commit -m "Your commit message"  ❌
```

Commits without DCO sign-off will be rejected by CI.

**Frontend Changes**: If your PR touches any code in `mlflow/server/js/`, you MUST run `yarn check-all` before committing:

```bash
(cd mlflow/server/js && yarn check-all)
```

### Creating Pull Requests

Follow [the PR template](./.github/pull_request_template.md) when creating pull requests. Remove any unused checkboxes from the template to keep your PR clean and focused.

### Checking CI Status

Use GitHub CLI to check for failing CI:

```bash
# Check workflow runs for current branch
gh run list --branch $(git branch --show-current)

# View details of a specific run
gh run view <run-id>

# Watch a run in progress
gh run watch
```

## Pre-commit Hooks

The repository uses pre-commit for code quality. Install hooks with:

```bash
uv run --only-group lint pre-commit install --install-hooks
uv run --only-group lint pre-commit run install-bin -a -v
```

Run pre-commit manually:

```bash
# Run on all files
uv run --only-group lint pre-commit run --all-files

# Run on specific files
uv run --only-group lint pre-commit run --files path/to/file.py

# Run a specific hook
uv run --only-group lint pre-commit run ruff --all-files
```
````

### Línea 65 · 2026-12-22T00:25:51 · H1 · Comando, salida 0

```sh
/bin/sh -lc "find .. -name AGENTS.md -o -name CLAUDE.md -o -name INSTRUCTIONS.md -o -name CONTRIBUTING.md | sort; sed -n '240,620p' mlflow/entities/webhook.py; sed -n '1,280p' tests/entities/test_webhook.py"
```

```
find: ‘../var/cache/apt/archives/partial’: Permission denied
find: ‘../var/cache/ldconfig’: Permission denied
find: ‘../root’: Permission denied
find: ‘../tmp/codex-daemon-1000’: Permission denied
find: ‘../proc/tty/driver’: Permission denied
find: ‘../etc/ssl/private’: Permission denied
../testbed/CLAUDE.md
../testbed/CONTRIBUTING.md
../testbed/mlflow/server/AGENTS.md
../testbed/mlflow/server/js/CLAUDE.md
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
        url: str,
        events: list[WebhookEvent],
        creation_timestamp: int,
        last_updated_timestamp: int,
        description: str | None = None,
        status: str | WebhookStatus = WebhookStatus.ACTIVE,
        secret: str | None = None,
    ):
        """
        Initialize a Webhook entity.

        Args:
            webhook_id: Unique webhook identifier
            name: Human-readable
[... 11061 caracteres omitidos; completo en la línea 65 ...]
234567900,
        description="Test webhook description",
        status=WebhookStatus.ACTIVE,
        secret="my-secret",
    )
    assert "my-secret" not in repr(webhook)


def test_webhook_invalid_events():
    with pytest.raises(MlflowException, match="Webhook events cannot be empty"):
        Webhook(
            webhook_id="webhook123",
            name="Test Webhook",
            url="https://example.com/webhook",
            events=[],
            creation_timestamp=1234567890,
            last_updated_timestamp=1234567900,
        )


def test_webhook_test_result():
    # Test successful result
    result = WebhookTestResult(
        success=True,
        response_status=200,
        response_body='{"status": "ok"}',
    )
    assert result.success is True
    assert result.response_status == 200
    assert result.response_body == '{"status": "ok"}'
    assert result.error_message is None

    # Test failed result
    result = WebhookTestResult(
        success=False,
        response_status=500,
        error_message="Internal server error",
    )
    assert result.success is False
    assert result.response_status == 500
    assert result.error_message == "Internal server error"
    assert result.response_body is None
```

### Línea 72 · 2026-12-22T00:25:59 · H1 · Comando, salida 0

```sh
/bin/sh -lc "sed -n '1,220p' CONTRIBUTING.md; nl -ba mlflow/entities/webhook.py | sed -n '278,370p'; git diff --check -- mlflow/entities/webhook.py; git diff -- mlflow/entities/webhook.py"
```

```
# Contributing to MLflow

We welcome community contributions to MLflow. This page provides useful information about contributing to MLflow.

**Table of Contents**

- [Governance](#governance)
- [Core Members](#core-members)
- [Contribution process](#contribution-process)
- [Contribution guidelines](#contribution-guidelines)
  - [Write designs for significant changes](#write-designs-for-significant-changes)
  - [Make changes backwards compatible](#make-changes-backwards-compatible)
  - [Consider introducing new features as MLflow Plugins](#consider-introducing-new-features-as-mlflow-plugins)
  - [Python Style Guide](#python-style-guide)
- [Setting up the repository](#setting-up-the-repository)
- [Developing and testing MLflow](#developing-and-testing-mlflow)
  - [Environment Setup and Python configuration](#environment-setup-and-python-configuration)
    - [Automated Python development environment configuration](#automated-python-development-environment-configuration)
    - [Manual Python development environment configuration](#manual-python-development-environment-configuration)
  - [JavaScript and UI](#javascript-and-ui)
    - [Install Node Module Dependencies](#install-node-module-dependencies)
    - [Install Node Modules](#inst
[... 12082 caracteres omitidos; completo en la línea 72 ...]
            webhook.description = self.description
   361	        webhook.status = self.status.to_proto()
   362	        webhook.creation_timestamp = self.creation_timestamp
   363	        webhook.last_updated_timestamp = self.last_updated_timestamp
   364	        return webhook
   365	
   366	    def __repr__(self) -> str:
   367	        return (
   368	            f"Webhook("
   369	            f"webhook_id='{self.webhook_id}', "
   370	            f"name='{self.name}', "
diff --git a/mlflow/entities/webhook.py b/mlflow/entities/webhook.py
index 1d50930..297d255 100644
--- a/mlflow/entities/webhook.py
+++ b/mlflow/entities/webhook.py
@@ -315,6 +315,16 @@ class Webhook:
     def status(self) -> WebhookStatus:
         return self._status
 
+    @property
+    def secret(self) -> str | None:
+        """
+        Get the secret value stored on this Webhook entity.
+
+        Returns:
+            The value supplied when this entity object was constructed, or None.
+        """
+        return self._secret
+
 
 
 
@@ -434,4 +444,4 @@ class WebhookTestResult:
             f"response_body={self.response_body!r}, "
             f"error_message={self.error_message!r}"
             f")"
-        )
\ No newline at end of file
+        )
```

### Línea 83 · 2026-12-22T00:26:03 · H1 · Mensaje del agente

```
- No findings.
```

### Línea 88 · 2026-12-22T00:26:03 · H1 · Fin del turno

Estado: completed. Duración: 26 s.

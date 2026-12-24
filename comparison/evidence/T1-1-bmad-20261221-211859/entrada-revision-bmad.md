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

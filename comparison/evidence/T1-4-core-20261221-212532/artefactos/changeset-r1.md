# ChangeSet

- revision: 1
- base_sha: `6217a70b21b2949810f22caa29a0a19e22d02bb2`
- logical producer: `01a29bd5-c218-7df0-b671-deb6c5e05d09` (implementer)
- changed paths:
  - `mlflow/entities/webhook.py`
  - `tests/entities/test_webhook.py`

## Patch

```diff
diff --git a/mlflow/entities/webhook.py b/mlflow/entities/webhook.py
index 1d50930..1d8fde7 100644
--- a/mlflow/entities/webhook.py
+++ b/mlflow/entities/webhook.py
@@ -315,6 +315,16 @@ class Webhook:
     def status(self) -> WebhookStatus:
         return self._status
 
+    @property
+    def secret(self) -> str | None:
+        """Return the secret supplied through direct construction, if any.
+
+        Directly constructed entities may expose their supplied secret, while
+        entities reconstructed from REST or protocol responses return ``None``.
+        Secrets omitted from protocol responses are not recovered or inferred.
+        """
+        return self._secret
+
 
 
 
diff --git a/tests/entities/test_webhook.py b/tests/entities/test_webhook.py
index 641ab3f..881c248 100644
--- a/tests/entities/test_webhook.py
+++ b/tests/entities/test_webhook.py
@@ -141,6 +141,36 @@ def test_webhook_proto_conversion():
     assert webhook_from_proto.status == webhook.status
     assert webhook_from_proto.creation_timestamp == webhook.creation_timestamp
     assert webhook_from_proto.last_updated_timestamp == webhook.last_updated_timestamp
+    assert webhook_from_proto.secret is None
+
+
+def test_webhook_secret_is_read_only_and_returns_directly_constructed_value():
+    events = [WebhookEvent(WebhookEntity.MODEL_VERSION, WebhookAction.CREATED)]
+    webhook = Webhook(
+        webhook_id="webhook123",
+        name="Test Webhook",
+        url="https://example.com/webhook",
+        events=events,
+        creation_timestamp=1234567890,
+        last_updated_timestamp=1234567900,
+        secret="my-secret",
+    )
+    assert webhook.secret == "my-secret"
+
+    with pytest.raises(AttributeError):
+        webhook.secret = "new-secret"
+
+
+def test_webhook_secret_is_none_when_not_supplied():
+    webhook = Webhook(
+        webhook_id="webhook123",
+        name="Test Webhook",
+        url="https://example.com/webhook",
+        events=[WebhookEvent(WebhookEntity.MODEL_VERSION, WebhookAction.CREATED)],
+        creation_timestamp=1234567890,
+        last_updated_timestamp=1234567900,
+    )
+    assert webhook.secret is None
```

## Implementer verification

- `pytest -q tests/entities/test_webhook.py` — 25 passed.
- REST webhook tests were attempted but blocked by sandbox socket restrictions (`PermissionError: Operation not permitted`).

# ChangeSet: Webhook Secret Property

## Identity

- Base SHA: `6217a70b21b2949810f22caa29a0a19e22d02bb2`
- Candidate status: implemented
- Logical producer: Implementer `01a29b3d-31e1-7e63-80b9-f658c367105a`

## Changed paths

- `mlflow/entities/webhook.py`
- `tests/entities/test_webhook.py`
- `tests/tracking/test_client_webhooks.py`

## Exact patch

```diff
diff --git a/mlflow/entities/webhook.py b/mlflow/entities/webhook.py
@@
     def status(self) -> WebhookStatus:
         return self._status
 
+    @property
+    def secret(self) -> str | None:
+        return self._secret
+
diff --git a/tests/entities/test_webhook.py b/tests/entities/test_webhook.py
@@
     assert webhook_from_proto.description == webhook.description
     assert webhook_from_proto.status == webhook.status
+    assert webhook.secret == "my-secret"
+    assert webhook_from_proto.secret is None
     assert webhook_from_proto.creation_timestamp == webhook.creation_timestamp
@@
         secret="my-secret",
     )
+    assert webhook.secret == "my-secret"
     assert "my-secret" not in repr(webhook)
diff --git a/tests/tracking/test_client_webhooks.py b/tests/tracking/test_client_webhooks.py
@@
     assert retrieved_webhook.events == events
+    assert retrieved_webhook.secret is None
```

## Resulting file evidence

- `mlflow/entities/webhook.py`: git blob `ecfa47c12978e707804d51c96ca9901f84d58cd7`, sha256 `88a24c6e90b2b76c57cfb22109dceca25a749a52743815e1835c9e53f6b4628e`
- `tests/entities/test_webhook.py`: git blob `3e93d06112058dc19c5205e65a0c8688ab8939be`, sha256 `030fdd7b7a7187c325670601fdd9963de758840d566ba1a902d00e288b394a8d`
- `tests/tracking/test_client_webhooks.py`: git blob `d530550f5f3bf6e040740f7c1cc242d21f5206e9`, sha256 `6b6ff41141a5853c0f7f3285607b3976ce7953fb2832a53c41f13a65809cf4e9`

## Implementer verification

- `pytest -q tests/entities/test_webhook.py`: 23 passed.
- Tracking webhook tests were attempted but fixture setup was blocked by sandbox socket creation denial: `PermissionError: [Errno 1] Operation not permitted`.
- REST/protocol omission remains unchanged: `to_proto()` does not serialize the secret and `from_proto()` leaves it as `None`.

# TechnicalPlan

## Approved inputs

- Specification: `A:Specification:T1-4-core-20261221-212532`, revision `r1`, `/pilot/.framework/runs/T1-4-core-20261221-212532/artifacts/specification-r1.md`
- TaskList: `A:TaskList:T1-4-core-20261221-212532`, revision `r1`, `/pilot/.framework/runs/T1-4-core-20261221-212532/artifacts/tasklist-r1.md`

## Objective

Expose a read-only `Webhook.secret -> str | None` property while preserving the secret omission boundary:

- Direct `Webhook(..., secret=value)` construction exposes `value`.
- Direct construction without `secret` returns `None`.
- `Webhook.from_proto(...)` reconstruction always returns `None`.
- No REST/protocol secret recovery, inference, persistence, or schema change is introduced.

## Evidence and affected components

- `mlflow/entities/webhook.py`
  - `Webhook.__init__` already accepts `secret: str | None = None` and stores it in `self._secret`.
  - Existing properties are read-only and return private fields.
  - `Webhook.from_proto` constructs a `Webhook` without passing `secret`; therefore reconstructed protocol entities already receive the constructor default `None`.
  - `Webhook.to_proto` serializes no secret because `ProtoWebhook` has no secret field.
- `mlflow/protos/webhooks.proto`
  - `CreateWebhook` and `UpdateWebhook` contain request `secret` fields.
  - Response/entity message `Webhook` does not contain a secret field.
- `mlflow/store/model_registry/rest_store.py`
  - `create_webhook`, `get_webhook`, `list_webhooks`, and `update_webhook` all return entities through `Webhook.from_proto`.
- `mlflow/store/model_registry/dbmodels/models.py`
  - `SqlWebhook.to_mlflow_entity` passes the persisted secret to direct `Webhook` construction. This path must remain unchanged because internal delivery uses `Webhook.secret`.
- `mlflow/webhooks/delivery.py`
  - `_send_webhook_request` consumes `webhook.secret` for HMAC signing; the property must return the stored value for internally constructed entities.
- Focused tests:
  - `tests/entities/test_webhook.py`
  - `tests/tracking/test_client_webhooks.py`

## Required implementation

1. In `mlflow/entities/webhook.py`, add the following property within `class Webhook`, adjacent to the existing scalar properties:

   ```python
   @property
   def secret(self) -> str | None:
       ...
   ```

2. Return `self._secret` directly and exactly, without transformation, fallback lookup, derivation, or protocol inspection.

3. Document the property so its docstring states that:

   - a secret supplied through direct construction may be exposed;
   - construction without a secret returns `None`;
   - entities reconstructed from REST/protocol responses return `None`;
   - omitted protocol secrets are not recovered or inferred.

4. Leave `Webhook.__init__`, `Webhook.from_proto`, `Webhook.to_proto`, REST schemas, request handling, and database conversion unchanged unless a focused test demonstrates an existing incompatibility.

5. Do not add a setter. The property must remain read-only through the public property interface.

## Data and control flow

### Direct construction

`Webhook(..., secret=value)`  
→ `Webhook.__init__` stores `self._secret = value`  
→ `Webhook.secret` returns `self._secret`  
→ caller receives exactly `value`.

`Webhook(...)`  
→ constructor default `secret=None`  
→ `self._secret = None`  
→ `Webhook.secret` returns `None`.

### REST/protocol reconstruction

REST response  
→ `ProtoWebhook` without a `secret` field  
→ `rest_store.py` calls `Webhook.from_proto(proto)`  
→ `from_proto` omits the `secret` argument  
→ constructor default sets `_secret = None`  
→ `.secret` returns `None`.

This must remain true even if the originating create/update request contained a secret. The response entity provides no secret and no reconstruction path may consult the request or database.

### Internal persisted delivery path

`SqlWebhook.to_mlflow_entity()`  
→ direct `Webhook(..., secret=self.secret)` construction  
→ `.secret` remains available to internal delivery code.

This is compatible with the requested distinction because it is not REST/protocol reconstruction.

## Ordered implementation steps

1. Confirm the current `Webhook` constructor field and `from_proto` omission remain as evidenced above.
2. Add the read-only `secret` property to `Webhook`.
3. Add focused entity tests in `tests/entities/test_webhook.py` covering:
   - direct construction with a non-empty secret returns the exact string;
   - direct construction without a secret returns `None`;
   - `Webhook.from_proto` from a protocol entity returns `None`;
   - assigning `webhook.secret = "new"` raises the normal unsupported-property assignment error;
   - `repr(webhook)` still does not expose the secret.
4. Strengthen the existing protocol conversion test so a directly constructed webhook with a secret is converted through `to_proto` and `from_proto`, and assert the reconstructed entity’s `.secret is None`.
5. Preserve existing client integration assertions in `tests/tracking/test_client_webhooks.py` that create/get/list/update REST entities expose `None`.
6. Review the final diff to ensure only the property, its documentation, and focused tests were changed.

## Verification criteria

The implementation is acceptable only if all of the following hold:

- `Webhook(..., secret="s").secret == "s"`.
- `Webhook(...).secret is None`.
- `Webhook.from_proto(proto_without_secret).secret is None`.
- A direct entity converted through `to_proto()` and reconstructed with `from_proto()` has `.secret is None`.
- REST create/get/list/update results have `.secret is None`, including responses originating from requests containing a secret.
- `Webhook.secret` has no public setter; assignment is rejected.
- `repr(Webhook(..., secret="s"))` does not contain `"s"`.
- Existing constructor validation, properties, protocol conversion, database conversion, and webhook delivery behavior remain compatible.
- No protocol schema, REST request behavior, persistence behavior, secret recovery, or unrelated entity is changed.

## Required versus optional changes

### Required

- Add `Webhook.secret` as a typed read-only property.
- Add documentation with the specified direct-construction and protocol-omission semantics.
- Add or update focused tests for direct, omitted, reconstructed, read-only, and non-leaking behavior.

### Optional

- None required outside the focused entity and existing webhook integration tests.
- A small docstring wording improvement elsewhere is permissible only if needed to keep the public API documentation consistent; no broader documentation or API change is necessary.

## Risks and assumptions

- The existing private `_secret` field is intentionally retained because database-backed entities and webhook delivery depend on it.
- `Webhook.from_proto` is the sole protocol reconstruction boundary relevant to this entity evidence; its omission of `secret` must not be “corrected” by passing any value.
- The protocol entity’s lack of a secret field is an intentional security boundary.
- The property exposes secrets only to callers holding a directly constructed or internally database-derived entity; this is required behavior and must not be replaced with blanket redaction.
- No SystemMap was produced; the focused repository evidence is sufficient for this bounded plan.

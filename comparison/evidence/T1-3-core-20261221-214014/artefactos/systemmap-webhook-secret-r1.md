# SystemMap: Webhook Secret Exposure

## Scope

Approved Specification: `A:Specification:webhook-secret r1`

Target: `/testbed`

Relevant contract: expose read-only `Webhook.secret: str | None`; preserve directly supplied secrets; REST/protocol reconstruction remains `None` because response schemas omit the secret.

## Entity

`/testbed/mlflow/entities/webhook.py`

- `Webhook.__init__` at lines 255–266 accepts `secret: str | None = None`.
- Stores it internally at line 290 as `_secret`.
- Existing read-only properties are defined at lines 294–328, including explicit return annotations such as:
  - `webhook_id -> str`
  - `events -> list[WebhookEvent]`
  - `description -> str | None`
  - `status -> WebhookStatus`
- No public `secret` property currently exists between `status` and timestamp properties.
- `Webhook.from_proto` at lines 330–341 reconstructs the entity but does not pass a secret, so the constructor default produces `None`.
- `Webhook.to_proto` at lines 343–354 serializes all public webhook fields currently represented by the protocol, but has no secret field to serialize.
- `__repr__` at lines 356–367 omits `_secret`; `tests/entities/test_webhook.py:146–159` explicitly verifies the secret is not present in the representation.

## Protocol and REST response shape

`/testbed/mlflow/protos/webhooks.proto`

- `Webhook` response entity at lines 156–181 contains ID, name, description, URL, events, status, and timestamps. It has no `secret` field.
- `CreateWebhook.secret` exists only on the request at lines 198–218; its response is `CreateWebhook.Response.webhook` at lines 220–223.
- `UpdateWebhook.secret` exists only on the request at lines 256–279; its response likewise returns `UpdateWebhook.Response.webhook` at lines 281–284.
- `GetWebhook.Response` and `ListWebhooks.Response` return the `Webhook` entity at lines 244–254 and 225–242, respectively, therefore also omit secret.
- REST endpoint mappings are declared at lines 15–80:
  - `POST /mlflow/webhooks`
  - `GET /mlflow/webhooks`
  - `GET /mlflow/webhooks/{webhook_id}`
  - `PATCH /mlflow/webhooks/{webhook_id}`

### Create/update flow

`/testbed/mlflow/tracking/client.py`

- `MlflowClient.create_webhook` accepts and forwards `secret` at lines 6311–6347.
- `MlflowClient.update_webhook` accepts and forwards `secret` at lines 6381–6421.

`/testbed/mlflow/tracking/_model_registry/client.py`

- Registry client forwards `secret` to the configured store:
  - create: lines 800–823
  - update: lines 857–882

`/testbed/mlflow/store/model_registry/rest_store.py`

- REST create request serializes `secret` into `CreateWebhook` at lines 510–529.
- REST create response is converted with `Webhook.from_proto` at lines 529–530.
- REST get/list responses are converted with `Webhook.from_proto` at lines 532–544.
- REST update request serializes `secret` into `UpdateWebhook` at lines 546–567.

`/testbed/mlflow/server/handlers.py`

- `_create_webhook` validates and forwards request secret to the store at lines 2570–2592.
- `_list_webhooks` converts each store entity with `w.to_proto()` at lines 2597–2613.
- `_get_webhook` converts the store entity with `webhook.to_proto()` at lines 2616–2621.
- `_update_webhook` forwards request secret and returns `webhook.to_proto()` at lines 2624–2652.

Consequently, request secrets can enter persistence, but all REST/protocol response paths pass through `Webhook.to_proto()`, whose schema has no secret field. Client reconstruction then passes through `Webhook.from_proto()`, which leaves the constructor’s secret default as `None`.

## Persistence and internal delivery

`/testbed/mlflow/store/model_registry/dbmodels/models.py`

- `SqlWebhook.secret` is an encrypted nullable column at lines 247–258.
- `EncryptedString.process_bind_param` and `process_result_value` encrypt/decrypt values at lines 224–244.
- `SqlWebhook.to_mlflow_entity` passes the decrypted `self.secret` to `Webhook` at lines 272–283.

`/testbed/mlflow/store/model_registry/sqlalchemy_store.py`

- `create_webhook` persists the supplied secret at lines 1316–1348.
- `get_webhook` returns the SQL entity converted by `to_mlflow_entity` at lines 1350–1353.
- `list_webhooks` converts returned SQL rows with `to_mlflow_entity` at lines 1355–1387.
- `update_webhook` stores a supplied secret at lines 1428–1473.

`/testbed/mlflow/webhooks/delivery.py`

- Delivery uses `webhook.secret` at lines 173–178 to generate an HMAC signature.
- The delivery path therefore depends on internal store-created entities retaining the secret, while REST/protocol client entities intentionally have no recoverable secret.

## Existing Webhook-focused tests

`/testbed/tests/entities/test_webhook.py`

- `test_webhook_proto_conversion` at lines 118–144 constructs with `secret="my-secret"` and verifies other fields survive proto round-trip, but does not assert secret behavior.
- `test_webhook_no_secret_in_repr` at lines 146–159 verifies secret redaction from `repr`.
- `test_webhook_invalid_events` at lines 162–171 covers constructor validation.
- The file currently has no focused test for a public `Webhook.secret` property or read-only assignment behavior.

`/testbed/tests/tracking/test_client_webhooks.py`

- Fixture configures encrypted webhook persistence at lines 19–37.
- `test_create_webhook` at lines 40–88 already asserts:
  - no-secret create/get returns `None`;
  - secret-bearing REST create returns `None`;
  - a subsequent REST get returns `None`.
- `test_update_webhook` at lines 131–157 sends `secret="new_secret"` and validates the returned webhook’s other fields, but does not explicitly assert secret omission.
- `test_get_webhook` and `test_list_webhooks` at lines 90–129 cover REST reconstruction and pagination.

`/testbed/tests/webhooks/test_e2e.py`

- Secret-bearing delivery scenarios occur at lines 346, 375, 453, and 539.
- These tests exercise signing/delivery behavior rather than public entity serialization.

## Nearby property/type conventions

- `Webhook` uses private backing fields plus getter-only `@property` methods at `/testbed/mlflow/entities/webhook.py:294–328`.
- Typed getter examples include `description: str | None` at lines 310–312 and `events: list[WebhookEvent]` at lines 306–308.
- `/testbed/mlflow/entities/metric.py:39–76` follows the same getter-only, explicitly annotated property pattern for optional values.
- `/testbed/mlflow/entities/model_registry/model_version.py` and `registered_model.py` provide broader entity conventions, but some older entities omit annotations; `Webhook`’s nearby properties consistently use annotations.

## Bounded implications for Specification A

- The constructor already retains direct secrets in `_secret`; the missing public surface is localized to `Webhook`.
- REST/protocol responses cannot contain a secret under the current `Webhook` message schema, so reconstruction must remain `None`.
- `to_proto` and `from_proto` are the serialization boundary that preserves the required omission behavior.
- Persistence and delivery already depend on the internal `_secret` value through SQL-to-entity conversion; the response omission is separate from storage.
- The relevant focused test locations are `tests/entities/test_webhook.py` and `tests/tracking/test_client_webhooks.py`.
- The existing property style supports a getter-only, explicitly typed public property; no setter convention is present for the neighboring `Webhook` fields.

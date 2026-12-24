## TaskList

### T1. Inspect the existing `Webhook` entity contract

- Locate the current constructor and REST/protocol reconstruction path in `/testbed/mlflow/entities/webhook.py`.
- Identify how constructor-supplied fields are stored and how response-derived entities are instantiated.
- Confirm the existing compatibility surface that must remain unchanged.
- Do not alter files during this decomposition task.

Traceability: FR-2, FR-3, FR-4, FR-5, FR-8; AC-1, AC-2, AC-3, AC-4, AC-7.

### T2. Define the `secret` property contract

- Add the public read-only property with interface `secret -> str | None`.
- Ensure its documentation describes:
  - direct construction with a secret exposes that supplied value;
  - construction without a secret returns `None`;
  - protocol/REST-reconstructed entities return `None`;
  - omitted secrets are not recovered or inferred.

Traceability: FR-1, FR-6, FR-7; AC-5, AC-6, AC-8.

### T3. Preserve direct-construction semantics

- Ensure `Webhook(..., secret=value).secret` returns the exact supplied value.
- Ensure `Webhook(...).secret` returns `None`.
- Preserve all existing constructor behavior unrelated to this property.

Traceability: FR-2, FR-3, FR-8; AC-1, AC-2, AC-7.

### T4. Preserve the protocol security boundary

- Ensure REST/protocol reconstruction does not expose a secret.
- Ensure reconstruction returns `None` even when a prior create request contained a secret.
- Do not add secret recovery, inference, transport, persistence, or caching.

Traceability: FR-4, FR-5, FR-7; AC-3, AC-4, AC-6.

### T5. Verify read-only and compatibility behavior

- Verify the property has no supported setter.
- Verify direct construction, construction without a secret, and REST/protocol reconstruction.
- Verify the existing relevant test suite remains compatible.
- Add or update focused tests only as needed to cover the specified behavior.

Traceability: FR-1, FR-6, FR-8; AC-1 through AC-8.

### T6. Confirm bounded completion

- Confirm changes are limited to the `Webhook.secret` feature and required compatibility tests/documentation.
- Confirm no unrelated files, APIs, schemas, or security behavior were changed.

Traceability: Scope constraints; AC-6, AC-7.

## Specification

### 1. Requested outcome

Add a read-only `Webhook.secret` property in `/testbed/mlflow/entities/webhook.py` with interface:

```python
secret -> str | None
```

The property must expose secrets only when they were supplied through direct construction. Secrets must not be recovered or inferred from REST/protocol responses.

### 2. Scope

In scope:

- Add the read-only `Webhook.secret` property.
- Preserve a secret supplied to direct `Webhook(..., secret=value)` construction.
- Return `None` for direct construction without a secret.
- Return `None` for entities reconstructed from REST/protocol responses, regardless of any secret used in the original create request.
- Preserve existing `Webhook` behavior and compatibility.
- Document the property using the requested secret-handling semantics.

Out of scope:

- Changes to REST or protocol schemas.
- Changes to create-request behavior.
- Secret persistence, transport, recovery, derivation, or caching.
- Changes to unrelated entities, APIs, or webhook behavior.
- Any broader security or architecture changes.

### 3. Functional requirements

FR-1. `Webhook` exposes a public read-only `secret` property.

FR-2. When directly constructed with `Webhook(..., secret=value)`, accessing `.secret` returns exactly `value`.

FR-3. When directly constructed without a secret, accessing `.secret` returns `None`.

FR-4. When a `Webhook` is reconstructed from a REST/protocol response, accessing `.secret` returns `None`.

FR-5. A REST/protocol-reconstructed entity must return `None` even when the corresponding create request previously contained a secret.

FR-6. The property must not provide a setter or another mutation path through the property interface.

FR-7. The implementation must not invent, reconstruct, infer, or retrieve secrets omitted from protocol responses.

FR-8. Existing compatible `Webhook` construction and behavior must remain unchanged except for the addition of this property.

### 4. Behavioral examples

| Construction/source | `webhook.secret` |
|---|---|
| `Webhook(..., secret="value")` | `"value"` |
| `Webhook(...)` | `None` |
| REST/protocol response with no secret field | `None` |
| REST/protocol response corresponding to a create request with `secret="value"` | `None` |

### 5. Constraints and assumptions

- The target file is `/testbed/mlflow/entities/webhook.py`.
- Protocol responses omit secrets by design.
- The `secret` property is read-only.
- The property’s type is `str | None`.
- “Supplied docstring semantics” means the documentation must state that directly supplied secrets may be exposed through this property, while reconstructed protocol entities do not expose secrets and return `None`.
- No implementation architecture is prescribed.
- Existing compatibility includes current supported constructors, REST/protocol reconstruction, and unrelated `Webhook` behavior.

### 6. Acceptance criteria

AC-1. A direct `Webhook(..., secret="s")` instance returns `"s"` from `.secret`.

AC-2. A direct `Webhook(...)` instance returns `None` from `.secret`.

AC-3. A `Webhook` reconstructed from a REST/protocol response returns `None` from `.secret`.

AC-4. The reconstruction behavior remains `None` when the originating create request had a secret.

AC-5. Attempting to assign through the property, such as `webhook.secret = "new"`, is not supported.

AC-6. No code path recovers, derives, invents, or reintroduces a secret for protocol-reconstructed entities.

AC-7. Existing `Webhook` construction and behavior remain compatible.

AC-8. The property has the declared `str | None` interface and documents the required secret-handling semantics.

### 7. Traceability

- FR-1, FR-6, FR-8 → AC-5, AC-7, AC-8
- FR-2 → AC-1
- FR-3 → AC-2
- FR-4, FR-5 → AC-3, AC-4
- FR-7 → AC-6
- Scope and compatibility constraints → AC-7

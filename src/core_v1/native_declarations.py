"""Native D5/D7.4/D7.5 declaration validation; no synthetic agent decisions."""
from __future__ import annotations
import json
from .models import ArtifactRef

def native_object(text: str | None, role: str) -> dict:
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError(f"{role}: missing native final text")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{role}: native final is not JSON") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"{role}: native final is not an object")
    return data

def declared_decomposition(text: str | None) -> tuple[str, str]:
    data = native_object(text, "Decomposer")
    spec, tasks = data.get("specification_markdown"), data.get("task_list_markdown")
    if not isinstance(spec, str) or not spec.strip():
        raise RuntimeError("Decomposer did not provide Specification")
    if not isinstance(tasks, str) or not tasks.strip():
        raise RuntimeError("Decomposer did not provide TaskList")
    return spec, tasks

def declared_plan(
    text: str | None, *, expected_revision: int = 1,
    expected_artifact_id: str | None = None,
) -> tuple[str, int, str]:
    data = native_object(text, "Architect")
    ident, revision = data.get("artifact_id"), data.get("revision")
    content = data.get("technical_plan_markdown")
    if not isinstance(ident, str) or not ident.strip() or ident != ident.strip():
        raise RuntimeError("Architect did not declare a valid literal artifact_id")
    if data.get("artifact_type") != "TechnicalPlan":
        raise RuntimeError("Architect did not declare TechnicalPlan")
    if type(revision) is not int or revision != expected_revision:
        raise RuntimeError(
            f"Architect must declare TechnicalPlan revision {expected_revision}"
        )
    if expected_artifact_id is not None and ident != expected_artifact_id:
        raise RuntimeError("Architect changed TechnicalPlan artifact_id during revision")
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Architect did not provide TechnicalPlan content")
    return ident, revision, content

def declared_exploration_choice(
    text: str | None, *, expected_revision: int = 1,
    expected_artifact_id: str | None = None,
) -> tuple[bool, str | None]:
    data = native_object(text, "Architect")
    choice, scope = data.get("needs_explorer"), data.get("exploration_scope")
    if type(choice) is not bool:
        raise RuntimeError("Architect did not declare needs_explorer")
    if choice and (not isinstance(scope, str) or not scope.strip()):
        raise RuntimeError("Architect Explorer request has no scope")
    if not choice:
        declared_plan(text, expected_revision=expected_revision,
                      expected_artifact_id=expected_artifact_id)
    return choice, scope.strip() if isinstance(scope, str) and scope.strip() else None

def gate_request_key(gate_id: str) -> str:
    return {"S01": "s01_request", "S02": "s02_request", "S07/S08": "s07_s08_request"}[gate_id]

def gate_request_schema(gate_id: str, count: int) -> dict:
    ref = {"type": "object", "additionalProperties": False,
           "required": ["artifact_id", "artifact_type", "revision"],
           "properties": {"artifact_id": {"type": "string", "minLength": 1},
                          "artifact_type": {"type": "string", "minLength": 1},
                          "revision": {"type": "integer", "minimum": 1}}}
    request = {"type": "object", "additionalProperties": False,
               "required": ["gate_id", "status", "purpose", "artifact_refs"],
               "properties": {"gate_id": {"type": "string"}, "status": {"type": "string"},
                              "purpose": {"type": "string", "minLength": 1},
                              "artifact_refs": {"type": "array", "minItems": count,
                                                "maxItems": count, "items": ref}}}
    return {"type": "object", "additionalProperties": False,
            "required": [gate_request_key(gate_id)],
            "properties": {gate_request_key(gate_id): request}}

def validate_gate_declaration(text: str | None, gate_id: str,
                              expected: list[ArtifactRef]) -> str:
    data = native_object(text, "Orchestrator")
    request = data.get(gate_request_key(gate_id))
    if not isinstance(request, dict):
        raise RuntimeError(f"Orchestrator did not declare {gate_id} request")
    if request.get("gate_id") != gate_id or request.get("status") != "PENDING":
        raise RuntimeError(f"Orchestrator did not declare {gate_id} PENDING")
    purpose = request.get("purpose")
    if not isinstance(purpose, str) or not purpose.strip():
        raise RuntimeError("Orchestrator did not declare Gate purpose")
    refs = request.get("artifact_refs")
    if not isinstance(refs, list) or len(refs) != len(expected):
        raise RuntimeError("Orchestrator declared incorrect Gate review cardinality")
    actual = []
    for row in refs:
        if not isinstance(row, dict):
            raise RuntimeError("Malformed native Gate reference")
        key = (row.get("artifact_id"), row.get("artifact_type"), row.get("revision"))
        if not isinstance(key[0], str) or not key[0] or not isinstance(key[1], str):
            raise RuntimeError("Malformed native Gate identity")
        if type(key[2]) is not int or key[2] < 1:
            raise RuntimeError("Malformed native Gate revision")
        actual.append(key)
    expected_keys = {(x.artifact_id, x.artifact_type, x.revision) for x in expected}
    if len(set(actual)) != len(actual) or set(actual) != expected_keys:
        raise RuntimeError("Native Gate refs diverge from published Artifact refs")
    return purpose.strip()


def gate_review_update_key(gate_id: str) -> str:
    """Distinguish updating a pending review from opening a new Gate."""
    if gate_id not in {"S01", "S02"}:
        raise ValueError("Optional review refresh is defined only for S01/S02")
    return {"S01": "s01_review_update", "S02": "s02_review_update"}[gate_id]


def gate_review_update_schema(gate_id: str, count: int) -> dict:
    ref = {
        "type": "object", "additionalProperties": False,
        "required": ["artifact_id", "artifact_type", "revision"],
        "properties": {
            "artifact_id": {"type": "string", "minLength": 1},
            "artifact_type": {"type": "string", "minLength": 1},
            "revision": {"type": "integer", "minimum": 1},
        },
    }
    request = {
        "type": "object", "additionalProperties": False,
        "required": ["gate_id", "status", "artifact_refs"],
        "properties": {
            "gate_id": {"type": "string"},
            "status": {"type": "string"},
            "artifact_refs": {
                "type": "array", "minItems": count, "maxItems": count,
                "items": ref,
            },
        },
    }
    key = gate_review_update_key(gate_id)
    return {
        "type": "object", "additionalProperties": False,
        "required": [key], "properties": {key: request},
    }


def validate_gate_review_update(
    text: str | None, gate_id: str, expected: list[ArtifactRef],
) -> None:
    """Check the exact original Gate's updated PENDING review set."""
    obj = native_object(text, "Orchestrator")
    key = gate_review_update_key(gate_id)
    declared = obj.get(key)
    if not isinstance(declared, dict):
        raise RuntimeError("Orchestrator omitted native Gate review update")
    if declared.get("gate_id") != gate_id or declared.get("status") != "PENDING":
        raise RuntimeError("Gate review update must keep original Gate PENDING")
    refs = declared.get("artifact_refs")
    if not isinstance(refs, list) or len(refs) != len(expected):
        raise RuntimeError("Gate review update has incorrect review cardinality")
    actual = []
    for row in refs:
        if not isinstance(row, dict):
            raise RuntimeError("Malformed native review ArtifactRef")
        ident = (row.get("artifact_id"), row.get("artifact_type"), row.get("revision"))
        if (not isinstance(ident[0], str) or not ident[0]
                or not isinstance(ident[1], str) or not ident[1]
                or type(ident[2]) is not int or ident[2] < 1):
            raise RuntimeError("Malformed native review Artifact identity")
        actual.append(ident)
    valid = {(x.artifact_id, x.artifact_type, x.revision) for x in expected}
    if len(set(actual)) != len(actual) or set(actual) != valid:
        raise RuntimeError("Native Gate review update diverges from Artifact registry")

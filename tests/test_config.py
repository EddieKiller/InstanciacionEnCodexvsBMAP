import json
from pathlib import Path
import tomllib

from core_v1.validation import SchemaSet


def test_specialists_are_registered():
    cfg=tomllib.loads((Path(__file__).parents[1]/".codex"/"config.toml").read_text())
    assert cfg["model"]=="gpt-5.6-luna"
    assert cfg["model_reasoning_effort"]=="medium"
    assert cfg["agents"]["max_concurrent_threads_per_session"]==1
    for role in ("decomposer","explorer","architect","implementer","verifier","security_auditor"):
        assert "config_file" in cfg["agents"][role]



def test_verifier_owns_testsuite_contract():
    root = Path(__file__).parents[1]
    contracts = tomllib.loads(
        (root / ".framework" / "contracts.toml").read_text()
    )

    implementer_io = contracts["io_contracts"]["implementer"]
    verifier_io = contracts["io_contracts"]["verifier"]
    implementer_access = contracts["access_policies"]["implementer"]
    verifier_access = contracts["access_policies"]["verifier"]

    assert "TestSuite" not in implementer_io["output"]
    assert "TestSuite" not in implementer_access["create"]
    assert "TestSuite" not in implementer_access["write"]

    assert "TestSuite" in verifier_io["output"]
    assert "TestSuite" in verifier_access["create"]
    assert "TestSuite" in verifier_access["write"]
    assert "Codebase" not in verifier_access["write"]


def test_run_manifest_schema_uses_canonical_v5_v8_baseline():
    root = Path(__file__).parents[1]
    schemas = SchemaSet(root / ".framework" / "schemas")
    manifest = json.loads(
        (root / ".framework" / "run-manifest.template.json").read_text(
            encoding="utf-8"
        )
    )

    assert manifest["obligations_version"] == "Core-V1-v8"
    schemas.validate("run-manifest.schema.json", manifest)

    manifest["run_kind"] = "synthetic_smoke"
    manifest["benchmark"] = "synthetic"
    schemas.validate("run-manifest.schema.json", manifest)

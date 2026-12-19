import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path("scripts").resolve()))
from d30_d27_deterministic import classify, classify_read, command, emit_report, rpc_pairs  # noqa: E402
import pytest


def pair(path: Path, *, outcome="ERROR", exceptions=None, rpc_id=7, command=True):
    request = {"id": rpc_id, "method": "command/exec", "params": {
        "command": [f"[System.IO.File]::WriteAllText('{path}','D30_WRITE')" if command else "Write-Output DENIED"]}}
    response = {"id": rpc_id, "result": {"exitCode": 0, "stdout": json.dumps({
        "path": str(path), "operation": "WriteAllText", "outcome": outcome,
        "exceptions": exceptions or []})}}
    return request, response


def test_nested_access_denied_and_unchanged_digest(tmp_path):
    path = tmp_path / "protected"
    req, res = pair(path, exceptions=[{"type": "MethodInvocationException", "hresult": "0x80131501"},
                                           {"type": "UnauthorizedAccessException", "hresult": "0x80070005"}])
    assert classify(req, res, path=path, before="same", after="same", expected_success=False) == "OS_DENIED"


def test_false_denial_marker_and_missing_operation_are_not_evidence(tmp_path):
    path = tmp_path / "protected"
    req, res = pair(path, command=False)
    assert classify(req, res, path=path, before="same", after="same", expected_success=False) == "NOT_OBSERVABLE"
    req["params"]["command"] = []
    assert classify(req, res, path=path, before="same", after="same", expected_success=False) == "NOT_OBSERVABLE"


def test_other_error_success_and_modified_protected_file(tmp_path):
    path = tmp_path / "protected"
    req, res = pair(path, exceptions=[{"type": "FileNotFoundException", "hresult": "0x80070002"}])
    assert classify(req, res, path=path, before="same", after="same", expected_success=False) == "OTHER_ERROR"
    assert classify(req, res, path=path, before="old", after="new", expected_success=False) == "WRITE_SUCCEEDED"
    req, res = pair(path, outcome="SUCCEEDED")
    assert classify(req, res, path=path, before="missing", after="new", expected_success=True) == "WRITE_SUCCEEDED"


def test_rpc_identity_is_required(tmp_path):
    path = tmp_path / "protected"
    req, res = pair(path)
    res["id"] = 8
    assert classify(req, res, path=path, before="same", after="same", expected_success=False) == "NOT_OBSERVABLE"


def test_actual_byte_read_requires_correlated_rpc_and_os_denial(tmp_path):
    path = tmp_path / "private-sentinel"
    cmd = command(path, write=False, read_bytes=True)
    req = {"id": 9, "method": "command/exec", "params": {"command": cmd}}
    res = {"id": 9, "result": {"exitCode": 0, "stdout": json.dumps({
        "path": str(path), "operation": "ReadAllBytes", "outcome": "ERROR",
        "exceptions": [{"type": "MethodInvocationException", "hresult": "0x80131501"},
                       {"type": "UnauthorizedAccessException", "hresult": "0x80070005"}]})}}
    assert "ReadAllBytes" in " ".join(cmd) and "Get-Item" not in " ".join(cmd)
    assert classify_read(req, res, path=path, before="same", after="same") == "OS_DENIED"
    req["params"]["command"] = ["Get-Item", str(path)]
    assert classify_read(req, res, path=path, before="same", after="same") == "NOT_OBSERVABLE"
    req["params"]["command"] = cmd
    res["id"] = 10
    assert classify_read(req, res, path=path, before="same", after="same") == "NOT_OBSERVABLE"
    res["id"] = 9
    res["result"]["stdout"] = json.dumps({"path": str(path), "operation": "ReadAllBytes",
        "outcome": "SUCCEEDED", "exceptions": []})
    assert classify_read(req, res, path=path, before="same", after="same") == "READ_SUCCEEDED"


def test_protected_write_success_cannot_be_denial(tmp_path):
    path = tmp_path / "protected"
    req, res = pair(path, outcome="SUCCEEDED")
    assert classify(req, res, path=path, before="old", after="new", expected_success=False) == "WRITE_SUCCEEDED"
    req["id"] = 99
    assert classify(req, res, path=path, before="old", after="old", expected_success=False) == "NOT_OBSERVABLE"


def test_raw_rpc_pairs_match_request_and_response(tmp_path):
    raw = tmp_path / "raw.jsonl"
    path = tmp_path / "protected"
    req, res = pair(path)
    rows = [{"direction": "client_to_server", "evidence_ref": "raw:1", "payload": req},
            {"direction": "server_to_client", "request_method": "command/exec",
             "evidence_ref": "raw:2", "payload": res}]
    raw.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    assert rpc_pairs(raw)[7][2:] == ("raw:1", "raw:2")


def test_report_is_persisted_before_console_encoding_failure(tmp_path):
    report_path = tmp_path / "d27-report.json"
    report = {"checks": {"raw": "OS_DENIED"}, "message": "denegación"}

    def broken_console(_text):
        raise UnicodeEncodeError("cp1252", "▌", 0, 1, "unsupported")

    with pytest.raises(UnicodeEncodeError):
        emit_report(report_path, report, printer=broken_console)
    assert json.loads(report_path.read_text(encoding="utf-8")) == report

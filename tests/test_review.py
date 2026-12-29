import json
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from src.review import ComplianceStatus, review_terraform

POLICY = "R1. Enable versioning."
CODE = 'resource "aws_s3_bucket" "docs" {}'
FINDING = {
    "requirement_id": "R1",
    "status": "insufficient_evidence",
    "evidence": "No versioning configuration supplied.",
    "remediation": None,
}


def client(*findings):
    llm = Mock()
    result = llm.generate.return_value
    result.text = json.dumps({"findings": findings})
    result.stop_reason = "end_turn"
    return llm


def test_review_preserves_telemetry_and_separates_instructions():
    llm = client(FINDING)
    review, result = review_terraform(llm, CODE, POLICY)
    assert review.findings[0].status is ComplianceStatus.INSUFFICIENT_EVIDENCE
    assert result is llm.generate.return_value
    request = llm.generate.call_args
    assert POLICY in request.args[0] and CODE in request.args[0]
    assert "insufficient_evidence" in request.kwargs["system_prompt"]


@pytest.mark.parametrize(
    "change", [{"status": "unknown"}, {"evidence": "  "}, {"extra": 1}]
)
def test_invalid_finding(change):
    with pytest.raises(ValidationError):
        review_terraform(client(FINDING | change), CODE, POLICY)


@pytest.mark.parametrize("ids", [["R1"], ["R1", "R1"], ["R1", "R3"]])
def test_require_exact_coverage(ids):
    llm = client(*(FINDING | {"requirement_id": i} for i in ids))
    with pytest.raises(ValueError, match="one finding"):
        review_terraform(llm, CODE, POLICY + "\nR2. Enable logging.")


def test_invalid_json():
    llm = client()
    llm.generate.return_value.text = "invalid"
    with pytest.raises(ValidationError):
        review_terraform(llm, CODE, POLICY)


@pytest.mark.parametrize("reason", ["max_tokens", "content_filtered"])
def test_incomplete_response(reason):
    llm = client(FINDING)
    llm.generate.return_value.stop_reason = reason
    with pytest.raises(ValueError, match=reason):
        review_terraform(llm, CODE, POLICY)


@pytest.mark.parametrize("policy", ["", "No ID", POLICY + "\n" + POLICY])
def test_bad_policy_skips_inference(policy):
    llm = client()
    with pytest.raises(ValueError):
        review_terraform(llm, CODE, policy)
    llm.generate.assert_not_called()


def test_cli_json_and_metrics(tmp_path, monkeypatch, capsys):
    from src import review

    code = tmp_path / "example.tf"
    policy = tmp_path / "policy.txt"
    code.write_text(CODE)
    policy.write_text(POLICY)
    llm = client(FINDING)
    llm.generate.return_value.summary.return_value = "12 tokens"
    monkeypatch.setattr(review, "BedrockLLM", lambda: llm)
    monkeypatch.setattr(
        "sys.argv", ["review", str(code), str(policy), "--mode", "compliance"]
    )
    review.main()
    output = capsys.readouterr()
    assert json.loads(output.out) == {"findings": [FINDING]}
    assert output.err.strip() == "12 tokens"

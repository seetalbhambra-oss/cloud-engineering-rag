import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from src.llm import BedrockLLM
from src.prompts import build_review_prompt
from src.reviewer import ArchitectureReviewer, ReviewValidationError
from src.schemas import ArchitectureReview

VALID = '{"summary":"Reviewed","findings":[],"limitations":[]}'


def response(text=VALID, stop="end_turn"):
    return SimpleNamespace(text=text, stop_reason=stop)


@pytest.fixture
def llm():
    return Mock(spec=BedrockLLM)


@pytest.mark.parametrize("failures", [0, 1, 2])
def test_valid_review_stops_immediately(llm, failures):
    llm.generate.side_effect = [response("invalid")] * failures + [response()]
    result = ArchitectureReviewer(llm).review("code", "policy")
    assert result == ArchitectureReview.model_validate_json(VALID)
    assert llm.generate.call_count == failures + 1


def test_corrections_keep_task_schema_and_only_latest_feedback(llm):
    llm.generate.side_effect = [
        response("not json"),
        response('{"summary":"private text","findings":[]}'),
        response(),
    ]
    ArchitectureReviewer(llm).review("code", "policy")
    initial, second, third = [call.kwargs for call in llm.generate.call_args_list]
    assert initial["prompt"] == build_review_prompt("code", "policy")
    assert (
        json.dumps(ArchitectureReview.model_json_schema()) in initial["system_prompt"]
    )
    for correction in (second, third):
        assert correction["system_prompt"] == initial["system_prompt"]
        assert correction["prompt"].startswith(initial["prompt"])
        assert "private text" not in correction["prompt"]
    assert "Invalid JSON" in second["prompt"]
    assert "Invalid JSON" not in third["prompt"]
    assert "limitations: Field required" in third["prompt"]


@pytest.mark.parametrize(
    "stop", ["content_filtered", "guardrail_intervened", "tool_use", "unknown"]
)
def test_blocked_or_unexpected_stop_rejects_even_valid_json(llm, stop):
    llm.generate.return_value = response(stop=stop)
    with pytest.raises(ReviewValidationError, match=stop):
        ArchitectureReviewer(llm).review("code", "policy")
    llm.generate.assert_called_once()


def test_truncation_and_invalid_json_share_budget(llm):
    llm.generate.side_effect = [response(stop="max_tokens"), response("{}"), response()]
    ArchitectureReviewer(llm).review("code", "policy")
    assert "max_tokens" in llm.generate.call_args_list[1].kwargs["prompt"]
    assert llm.generate.call_count == 3


@pytest.mark.parametrize("stop", ["end_turn", "max_tokens"])
def test_three_failed_attempts(llm, stop):
    llm.generate.return_value = response("{}", stop)
    with pytest.raises(ReviewValidationError, match="3 attempts") as error:
        ArchitectureReviewer(llm).review("code", "policy")
    assert llm.generate.call_count == 3
    if stop == "end_turn":
        assert isinstance(error.value.__cause__, ValidationError)
    else:
        assert "max_tokens" in str(error.value)


@pytest.fixture
def cli(llm, monkeypatch, tmp_path):
    from src import review

    code = tmp_path / "example.tf"
    policy = tmp_path / "policy.txt"
    code.write_text("code")
    policy.write_text("policy")
    monkeypatch.setattr(review, "BedrockLLM", lambda: llm)
    monkeypatch.setattr("sys.argv", ["review", str(code), str(policy)])
    return review.main


def generation(text, stop="end_turn"):
    from src.llm import InferenceResult

    return InferenceResult(text, "test", 0, 2000, 10, 5, 15, 80, stop, "req")


def test_cli_corrections(cli, llm, capsys):
    llm.generate.side_effect = [
        generation("bad"),
        generation(VALID, "max_tokens"),
        generation(VALID),
    ]
    cli()
    output = capsys.readouterr()
    assert json.loads(output.out) == json.loads(VALID)
    assert "Attempts: 3 | Corrections: 2 | Validation failures: 1" in output.err
    assert "30 input, 15 output, 45 total" in output.err
    assert "240 ms" in output.err
    assert "Stop: max_tokens" in output.err


def test_cli_validation_failure(cli, llm, capsys):
    llm.generate.return_value = generation("invalid")
    with pytest.raises(SystemExit, match="Review validation failed"):
        cli()
    output = capsys.readouterr()
    assert not output.out
    assert "Validation failures: 3" in output.err


def test_cli_service_failure(cli, llm, capsys):
    from botocore.exceptions import ClientError

    from src.llm import BedrockError

    error = ClientError(
        {"Error": {"Code": "AccessDeniedException", "Message": "Denied"}}, "Converse"
    )
    llm.generate.side_effect = [generation("invalid"), BedrockError(error)]
    with pytest.raises(SystemExit, match="Bedrock request failed.*AccessDenied"):
        cli()
    output = capsys.readouterr()
    assert not output.out
    assert "Attempts: 2" in output.err
    assert "15 total" in output.err
    assert llm.generate.call_count == 2


def test_metrics_reset(llm):
    reviewer = ArchitectureReviewer(llm)
    llm.generate.side_effect = [generation("bad"), generation(VALID), generation(VALID)]
    reviewer.review("code", "policy")
    reviewer.review("code", "policy")
    assert reviewer.telemetry.attempts == 1
    assert reviewer.telemetry.corrections == 0
    assert reviewer.telemetry.validation_failures == 0
    assert len(reviewer.telemetry.responses) == 1


def test_single_json_fence(llm):
    llm.generate.return_value = generation(f"```json\n{VALID}\n```")
    assert ArchitectureReviewer(llm).review("code", "policy").summary == "Reviewed"
    llm.generate.assert_called_once()


def test_prose_around_json_is_rejected(llm):
    llm.generate.return_value = generation(
        f"Here is the review:\n```json\n{VALID}\n```"
    )
    with pytest.raises(ReviewValidationError):
        ArchitectureReviewer(llm).review("code", "policy")

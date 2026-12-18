from types import SimpleNamespace
from unittest.mock import patch

import pytest
from botocore.exceptions import ClientError

from src.llm import BedrockError, BedrockLLM, InferenceResult
from src.main import main
from src.temperature_experiment import run_experiment


@pytest.fixture
def llm():
    settings = SimpleNamespace(
        model_id="test-model", aws_profile="offline", aws_region="eu-north-1"
    )
    with patch("src.llm.boto3.Session"):
        model = BedrockLLM(settings=settings)
    model.client.converse.return_value = {
        "output": {"message": {"content": [{"text": "Hello"}, {"text": " world"}]}},
        "usage": {"inputTokens": 7, "outputTokens": 2, "totalTokens": 9},
        "metrics": {"latencyMs": 123},
        "stopReason": "max_tokens",
        "ResponseMetadata": {"RequestId": "abc"},
    }
    return model


def test_generate(llm):
    result = llm.generate("Question", temperature=0.0, max_tokens=2)
    assert result == InferenceResult(
        "Hello world", "test-model", 0.0, 2, 7, 2, 9, 123, "max_tokens", "abc"
    )
    assert llm.client.converse.call_args.kwargs["inferenceConfig"] == {
        "temperature": 0.0,
        "maxTokens": 2,
    }


def test_main(llm, capsys):
    with (
        patch("src.main.BedrockLLM", return_value=llm),
        patch("builtins.input", side_effect=["Hi", "exit"]),
    ):
        main()

    llm.client.converse.assert_called_once()
    output = capsys.readouterr().out
    assert "Hello world" in output
    assert "123 ms" in output
    assert "Stop: max_tokens" in output
    assert "Goodbye." in output


def test_main_skips_blank_input_and_accepts_multiple_questions(llm, capsys):
    with (
        patch("src.main.BedrockLLM", return_value=llm),
        patch("builtins.input", side_effect=[" ", "Hi", "Next", " EXIT "]),
    ):
        main()
    output = capsys.readouterr().out
    assert "Please enter a question." in output
    assert output.count("Hello world") == 2
    assert llm.client.converse.call_count == 2
    assert "Goodbye." in output


def test_experiment(llm, capsys):
    assert run_experiment(llm, "Hi") == 9
    calls = llm.client.converse.call_args_list
    assert [c.kwargs["inferenceConfig"]["temperature"] for c in calls] == [0.0] * 3 + [
        0.5
    ] * 3 + [1.0] * 3
    assert capsys.readouterr().out.count("9 total") == 9


def aws_error(code):
    return ClientError(
        {
            "Error": {"Code": code, "Message": "Example failure"},
            "ResponseMetadata": {"RequestId": "req-123"},
        },
        "Converse",
    )


@pytest.mark.parametrize(
    "code",
    [
        "ThrottlingException",
        "AccessDeniedException",
        "ValidationException",
        "UnexpectedError",
    ],
)
def test_api_failure(llm, code):
    error = aws_error(code)
    llm.client.converse.side_effect = error
    with pytest.raises(BedrockError) as caught:
        llm.generate("Hi")
    assert caught.value.__cause__ is error
    assert caught.value.code == code
    assert caught.value.request_id == "req-123"
    assert "Example failure" in str(caught.value)
    llm.client.converse.assert_called_once()


@pytest.mark.parametrize("interrupt", [EOFError, KeyboardInterrupt])
def test_main_recovers_after_failure(llm, capsys, interrupt):
    call = llm.client.converse
    call.side_effect = [aws_error("ThrottlingException"), call.return_value]
    with (
        patch("src.main.BedrockLLM", return_value=llm),
        patch("builtins.input", side_effect=["Hi", "Retry", interrupt]),
    ):
        main()
    output = capsys.readouterr().out
    assert "Inference error: Bedrock ThrottlingException" in output
    assert "req-123" in output
    assert "Hello world" in output
    assert "Goodbye." in output


def test_experiment_continues_after_failure(llm, capsys):
    call = llm.client.converse
    call.side_effect = [aws_error("ServiceUnavailableException")] + [
        call.return_value
    ] * 8
    assert run_experiment(llm, "Hi") == 8
    output = capsys.readouterr()
    assert "ServiceUnavailableException" in output.err
    assert "Received 8/9 answers" in output.out


@pytest.mark.parametrize(
    "field, value, error",
    [
        ("prompt", None, TypeError),
        ("prompt", "", ValueError),
        ("prompt", " \t\n", ValueError),
        ("temperature", True, TypeError),
        ("temperature", "0.5", TypeError),
        ("temperature", -0.1, ValueError),
        ("temperature", 1.1, ValueError),
        ("temperature", float("nan"), ValueError),
        ("temperature", float("inf"), ValueError),
        ("max_tokens", True, TypeError),
        ("max_tokens", 1.5, TypeError),
        ("max_tokens", 0, ValueError),
        ("max_tokens", -1, ValueError),
    ],
)
def test_invalid_input_skips_bedrock(llm, field, value, error):
    arguments = {"prompt": "Hello", field: value}
    with pytest.raises(error, match=field):
        llm.generate(**arguments)
    llm.client.converse.assert_not_called()


@pytest.mark.parametrize("temperature", [0, 1.0])
def test_valid_inference_boundaries(llm, temperature):
    llm.generate("Hello", temperature=temperature, max_tokens=1)
    assert llm.client.converse.call_args.kwargs["inferenceConfig"] == {
        "temperature": temperature,
        "maxTokens": 1,
    }

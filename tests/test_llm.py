"""Exercise the Bedrock Converse contract offline with botocore Stubber."""

from contextlib import closing
from os import devnull
from types import SimpleNamespace
from unittest.mock import ANY, patch

import boto3
import pytest
from botocore.exceptions import ClientError
from botocore.stub import Stubber

from src.llm import BedrockError, BedrockLLM

MODEL = "amazon.nova-lite-v1:0"
PROMPT = "What is a NAT gateway?"


@pytest.fixture(scope="module")
def runtime():
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.delenv("AWS_PROFILE", raising=False)
        monkeypatch.delenv("AWS_DEFAULT_PROFILE", raising=False)
        monkeypatch.setenv("AWS_CONFIG_FILE", devnull)
        monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", devnull)
        session = boto3.Session(
            region_name="eu-north-1",
            aws_access_key_id="testing",
            aws_secret_access_key="testing",
        )
        client = session.client("bedrock-runtime")
    with closing(client):
        yield client


@pytest.fixture
def bedrock(runtime):
    settings = SimpleNamespace(
        model_id=MODEL, aws_profile="offline", aws_region="eu-north-1"
    )
    with Stubber(runtime) as stub:
        with patch("src.llm.boto3.Session") as factory:
            factory.return_value.client.return_value = runtime
            llm = BedrockLLM(settings=settings)
            factory.assert_called_once_with(
                profile_name="offline", region_name="eu-north-1"
            )
            client = factory.return_value.client
            client.assert_called_once_with("bedrock-runtime", config=ANY)
            config = client.call_args.kwargs["config"]
            assert config.connect_timeout == 5
            assert config.read_timeout == 60
            assert config.retries == {
                "mode": "standard",
                "total_max_attempts": 3,
            }
        yield llm, stub
        stub.assert_no_pending_responses()


def expected_request(temperature=0.2, max_tokens=500):
    return {
        "modelId": MODEL,
        "messages": [{"role": "user", "content": [{"text": PROMPT}]}],
        "inferenceConfig": {"temperature": temperature, "maxTokens": max_tokens},
    }


@pytest.mark.parametrize(
    "kwargs, extra",
    [
        pytest.param({}, {}, id="omitted"),
        pytest.param({"system_prompt": None}, {}, id="none"),
        pytest.param({"system_prompt": ""}, {}, id="empty"),
        pytest.param(
            {"system_prompt": "Answer briefly."},
            {"system": [{"text": "Answer briefly."}]},
            id="supplied",
        ),
    ],
)
def test_converse_system_field(bedrock, kwargs, extra):
    llm, stub = bedrock
    stub.add_response(
        "converse",
        {
            "output": {
                "message": {
                    "role": "assistant",
                    "content": [{"text": "A managed gateway."}],
                }
            },
            "stopReason": "end_turn",
            "usage": {"inputTokens": 7, "outputTokens": 4, "totalTokens": 11},
            "metrics": {"latencyMs": 245},
        },
        expected_request() | extra,
    )

    result = llm.generate(PROMPT, **kwargs)

    assert result.text == "A managed gateway."
    assert result.stop_reason == "end_turn"
    assert result.request_id is None
    assert "Request ID: unavailable" in result.summary()
    assert (result.input_tokens, result.output_tokens, result.total_tokens) == (
        7,
        4,
        11,
    )
    assert result.latency_ms == 245


def test_custom_settings_and_filtered_response(bedrock):
    llm, stub = bedrock
    stub.add_response(
        "converse",
        {
            "output": {"message": {"role": "assistant", "content": []}},
            "stopReason": "content_filtered",
            "usage": {"inputTokens": 7, "outputTokens": 0, "totalTokens": 7},
            "metrics": {"latencyMs": 90},
            "ResponseMetadata": {"RequestId": "filtered-123"},
        },
        expected_request(0.0, 100),
    )

    result = llm.generate(PROMPT, temperature=0.0, max_tokens=100)

    assert result.text == ""
    assert result.stop_reason == "content_filtered"
    assert result.request_id == "filtered-123"
    assert result.output_tokens == 0


@pytest.mark.parametrize(
    ("code", "status", "hint"),
    [
        ("ExpiredTokenException", 403, "Refresh your AWS session"),
        ("ServiceUnavailableException", 503, "Try again later"),
        ("AccessDeniedException", 403, "IAM permissions"),
        ("ValidationException", 400, "inference parameters"),
        ("ThrottlingException", 429, "token quotas"),
    ],
)
def test_service_error_guidance(bedrock, code, status, hint):
    llm, stub = bedrock
    stub.add_client_error(
        "converse",
        service_error_code=code,
        service_message="Request failed",
        http_status_code=status,
        expected_params=expected_request(),
    )

    with pytest.raises(BedrockError, match=hint) as caught:
        llm.generate(PROMPT)

    assert caught.value.code == code
    assert caught.value.request_id is None
    assert isinstance(caught.value.__cause__, ClientError)

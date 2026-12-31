from dataclasses import dataclass
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

if TYPE_CHECKING:
    from src.config import Settings


class BedrockError(RuntimeError):
    """An AWS API failure during inference."""

    def __init__(self, error: ClientError):
        details = error.response.get("Error", {})
        self.code = details.get("Code", "Unknown")
        self.request_id = error.response.get("ResponseMetadata", {}).get("RequestId")
        message = details.get("Message") or "Inference failed."
        hint = {
            "ThrottlingException": "Check request and token quotas before retrying.",
            "AccessDeniedException": "Check IAM permissions and model access.",
            "ValidationException": "Check the model ID and inference parameters.",
            "ServiceUnavailableException": "Try again later.",
            "ExpiredTokenException": "Refresh your AWS session.",
        }.get(self.code)
        if hint:
            message += f" {hint}"
        if self.request_id:
            message += f" (Request ID: {self.request_id})"
        super().__init__(f"Bedrock {self.code}: {message}")


@dataclass(frozen=True)
class InferenceResult:
    text: str
    model_id: str
    temperature: float
    max_tokens: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    latency_ms: int
    stop_reason: str
    request_id: str | None

    def summary(self) -> str:
        return (
            f"Model: {self.model_id} | Temperature: {self.temperature} | "
            f"Max tokens: {self.max_tokens}\n"
            f"Tokens: {self.input_tokens} input, {self.output_tokens} output, "
            f"{self.total_tokens} total | Bedrock latency: {self.latency_ms} ms | "
            f"Stop: {self.stop_reason} | Request ID: {self.request_id or 'unavailable'}"
        )


def create_runtime_client(settings: "Settings"):
    session = boto3.Session(
        profile_name=settings.aws_profile,
        region_name=settings.aws_region,
    )

    return session.client(
        "bedrock-runtime",
        config=Config(
            connect_timeout=5,
            read_timeout=60,
            retries={"mode": "standard", "total_max_attempts": 3},
        ),
    )


class BedrockLLM:
    def __init__(self, *, settings: "Settings | None" = None):
        if settings is None:
            from src.config import settings as default_settings

            settings = default_settings

        self.client = create_runtime_client(settings)
        self.model_id = settings.model_id

    def generate(
        self,
        prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 500,
        *,
        system_prompt: str | None = None,
    ) -> InferenceResult:
        """Validate inputs locally before submitting a Converse request."""
        if not isinstance(prompt, str):
            raise TypeError("prompt must be a string")
        if not prompt.strip():
            raise ValueError("prompt must contain non-whitespace text")

        if isinstance(temperature, bool) or not isinstance(temperature, (int, float)):
            raise TypeError("temperature must be a number")
        if not 0 <= temperature <= 1:
            raise ValueError("temperature must be between 0 and 1 inclusive")

        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int):
            raise TypeError("max_tokens must be an integer")
        if max_tokens < 1:
            raise ValueError("max_tokens must be at least 1")

        request = {
            "modelId": self.model_id,
            "messages": [
                {
                    "role": "user",
                    "content": [{"text": prompt}],
                }
            ],
            "inferenceConfig": {
                "temperature": temperature,
                "maxTokens": max_tokens,
            },
        }
        if system_prompt:
            request["system"] = [{"text": system_prompt}]

        try:
            response = self.client.converse(**request)
        except ClientError as exc:
            raise BedrockError(exc) from exc

        usage = response["usage"]
        content = response["output"]["message"]["content"]
        return InferenceResult(
            text="".join(block["text"] for block in content if "text" in block),
            model_id=self.model_id,
            temperature=temperature,
            max_tokens=max_tokens,
            input_tokens=usage["inputTokens"],
            output_tokens=usage["outputTokens"],
            total_tokens=usage["totalTokens"],
            latency_ms=response["metrics"]["latencyMs"],
            stop_reason=response["stopReason"],
            request_id=response.get("ResponseMetadata", {}).get("RequestId"),
        )

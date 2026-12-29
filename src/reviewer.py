import json
import re
from dataclasses import dataclass, field

from pydantic import ValidationError

from src.llm import BedrockLLM, InferenceResult
from src.prompts import (
    ARCHITECTURE_REVIEW_SYSTEM,
    build_review_prompt,
)
from src.schemas import ArchitectureReview, Finding

MAX_ATTEMPTS = 3  # Initial generation plus two corrections.


class ReviewValidationError(RuntimeError):
    """The model failed to produce a valid review."""


def _validation_feedback(error: ValidationError) -> str:
    # Unknown keys and input values may contain arbitrary model-generated text.
    fields = ArchitectureReview.model_fields.keys() | Finding.model_fields.keys()
    problems = []
    for item in error.errors(
        include_input=False, include_url=False, include_context=False
    )[:3]:
        path = ".".join(
            str(part) if isinstance(part, int) or part in fields else "<unknown>"
            for part in item["loc"]
        )
        problems.append(f"{path or 'response'}: {item['msg'][:140]}")
    return "; ".join(problems)


@dataclass
class ReviewTelemetry:
    """Generation calls and reported usage for one review."""

    attempts: int = 0
    validation_failures: int = 0
    responses: list[InferenceResult] = field(default_factory=list, repr=False)

    @property
    def corrections(self) -> int:
        return max(0, self.attempts - 1)

    def summary(self) -> str:
        lines = [f"Attempt {i}: {r.summary()}" for i, r in enumerate(self.responses, 1)]
        lines.append(
            f"Attempts: {self.attempts} | Corrections: {self.corrections} | "
            f"Validation failures: {self.validation_failures} | "
            f"Reported tokens: {sum(r.input_tokens for r in self.responses)} input, "
            f"{sum(r.output_tokens for r in self.responses)} output, "
            f"{sum(r.total_tokens for r in self.responses)} total | "
            f"Cumulative Bedrock latency: {sum(r.latency_ms for r in self.responses)} ms"
        )
        return "\n".join(lines)


class ArchitectureReviewer:
    def __init__(self, llm: BedrockLLM):
        self.llm = llm
        self.telemetry = ReviewTelemetry()

    def review(
        self,
        terraform_code: str,
        policy: str,
    ) -> ArchitectureReview:

        self.telemetry = ReviewTelemetry()
        if not terraform_code.strip() or not policy.strip():
            raise ValueError("Terraform and policy must both contain text.")
        schema = json.dumps(ArchitectureReview.model_json_schema())

        prompt = build_review_prompt(
            terraform_code,
            policy,
        )

        system_prompt = (
            ARCHITECTURE_REVIEW_SYSTEM
            + "\nReturn only a valid JSON object without Markdown fences."
            + "\nPut unverifiable requirements in limitations, not findings. "
            + "Distinguish policy grants from effective deployed access. "
            + "Mention each requirement ID in its description or limitation."
            + "\nFollow this JSON schema:\n"
            + schema
        )

        feedback = ""
        for attempt in range(1, MAX_ATTEMPTS + 1):
            self.telemetry.attempts = attempt
            result = self.llm.generate(
                prompt=prompt + feedback,
                system_prompt=system_prompt,
                temperature=0.0,
                max_tokens=2000,
            )

            self.telemetry.responses.append(result)
            if result.stop_reason == "max_tokens":
                problem = "Output truncated (max_tokens). Use shorter descriptions and evidence."
            elif result.stop_reason != "end_turn":
                raise ReviewValidationError(
                    f"Review stopped on attempt {attempt}: {result.stop_reason}."
                )
            else:
                try:
                    fence = re.fullmatch(
                        r"```(?:json)?[ \t]*\r?\n(.*?)\r?\n```",
                        result.text.strip(),
                        re.DOTALL | re.IGNORECASE,
                    )
                    payload = fence[1] if fence else result.text
                    return ArchitectureReview.model_validate_json(payload)
                except ValidationError as exc:
                    self.telemetry.validation_failures += 1
                    problem = _validation_feedback(exc)
                    if attempt == MAX_ATTEMPTS:
                        raise ReviewValidationError(
                            f"Invalid review after {attempt} attempts: {problem}"
                        ) from exc

            feedback = (
                f"\nPrevious attempt failed: {problem}\n"
                "Regenerate the complete review as a single JSON object matching "
                "the original schema. Do not include Markdown or commentary."
            )

        raise ReviewValidationError(
            f"Review truncated (max_tokens) after {MAX_ATTEMPTS} attempts."
        )

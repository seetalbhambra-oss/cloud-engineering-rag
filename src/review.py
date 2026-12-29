"""Validate a Bedrock policy review and emit JSON on stdout."""

import argparse
import json
import re
import sys
from enum import StrEnum
from pathlib import Path

from botocore.exceptions import BotoCoreError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.llm import BedrockError, BedrockLLM, InferenceResult
from src.prompts import ARCHITECTURE_REVIEW_SYSTEM, build_review_prompt
from src.reviewer import ArchitectureReviewer, ReviewValidationError


class ComplianceStatus(StrEnum):
    COMPLIANT = "compliant"
    NON_COMPLIANT = "non_compliant"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    requirement_id: str = Field(pattern=r"^R[1-9][0-9]*$")
    status: ComplianceStatus
    evidence: str = Field(min_length=1)
    remediation: str | None


class PolicyReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    findings: list[Finding] = Field(min_length=1)


def review_terraform(
    llm: BedrockLLM, terraform_code: str, policy: str
) -> tuple[PolicyReview, InferenceResult]:
    if not terraform_code.strip():
        raise ValueError("Terraform input is empty.")
    ids = []
    for line in policy.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"(R[1-9][0-9]*)\.\s+\S.*", line.strip())
        if not match:
            raise ValueError(
                "Use one requirement per line, e.g. R1. Enable versioning."
            )
        ids.append(match[1])
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Policy must contain unique requirement IDs.")

    system = (
        ARCHITECTURE_REVIEW_SYSTEM
        + """
Return only a JSON object matching the schema below. No Markdown fences.
Assess every requirement exactly once using its original ID.
Use non_compliant only for a demonstrated violation and compliant only for
demonstrated compliance. Otherwise use insufficient_evidence and explain
what cannot be verified. Distinguish configured permissions from effective
access. Cite configuration values or missing evidence in each finding.
Provide remediation for violations and use null when none is needed.
"""
    )
    result = llm.generate(
        build_review_prompt(terraform_code, policy),
        system_prompt=system + json.dumps(PolicyReview.model_json_schema()),
        max_tokens=1500,
    )
    if result.stop_reason != "end_turn":
        raise ValueError(f"Incomplete review (stop reason: {result.stop_reason}).")
    review = PolicyReview.model_validate_json(result.text)
    returned = [finding.requirement_id for finding in review.findings]
    if sorted(returned) != sorted(ids):
        raise ValueError(f"Expected one finding per ID {ids}, received {returned}.")
    return review, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("terraform", type=Path)
    parser.add_argument("policy", type=Path)
    parser.add_argument(
        "--mode", choices=("architecture", "compliance"), default="architecture"
    )
    args = parser.parse_args()
    try:
        code = args.terraform.read_text(encoding="utf-8")
        policy = args.policy.read_text(encoding="utf-8")
        llm = BedrockLLM()
        if args.mode == "compliance":
            review, result = review_terraform(llm, code, policy)
            print(result.summary(), file=sys.stderr)
        else:
            reviewer = ArchitectureReviewer(llm)
            try:
                review = reviewer.review(code, policy)
            finally:
                if reviewer.telemetry.attempts:
                    print(reviewer.telemetry.summary(), file=sys.stderr)
    except ReviewValidationError as exc:
        raise SystemExit(f"Review validation failed: {exc}") from None
    except (BedrockError, BotoCoreError) as exc:
        raise SystemExit(f"Bedrock request failed: {exc}") from None
    except ValidationError as exc:
        raise SystemExit(
            f"Invalid review JSON: {exc.errors(include_input=False)}"
        ) from None
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from None
    print(review.model_dump_json(indent=2))


if __name__ == "__main__":
    main()

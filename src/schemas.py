from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resource: str = Field(min_length=1)

    severity: Literal[
        "critical",
        "high",
        "medium",
        "low",
    ]

    category: Literal[
        "security",
        "reliability",
        "cost",
        "compliance",
    ]

    description: str = Field(min_length=1)
    evidence: str = Field(min_length=1)
    recommendation: str = Field(min_length=1)


class ArchitectureReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    findings: list[Finding]
    limitations: list[str]

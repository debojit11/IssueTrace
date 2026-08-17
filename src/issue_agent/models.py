from typing import Literal

from pydantic import BaseModel, Field


class IssueTriage(BaseModel):
    issue_type: Literal[
        "bug",
        "regression",
        "performance",
        "configuration",
        "documentation",
        "test_failure",
        "feature_request",
        "unknown",
    ]

    symptoms: list[str] = Field(
        description="Concrete symptoms reported in the issue."
    )

    expected_behavior: str = Field(
        description="What the reporter expected to happen."
    )

    actual_behavior: str = Field(
        description="What actually happened."
    )

    error_clues: list[str] = Field(
        description=(
            "Errors, status codes, exceptions, logs, "
            "or other diagnostic clues mentioned."
        )
    )

    reproduction_clues: list[str] = Field(
        description=(
            "Conditions or steps that may help reproduce "
            "the reported problem."
        )
    )


class InvestigationDecision(BaseModel):
    action: Literal[
        "search_repository",
        "find_tests",
        "read_file",
    ]

    target: str = Field(
        description=(
            "The search query or file path needed "
            "for the selected action."
        )
    )

    reason: str = Field(
        description=(
            "Short explanation of why this action "
            "is the best next investigation step."
        )
    )
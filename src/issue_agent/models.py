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


class RootCauseHypothesis(BaseModel):
    hypothesis: str = Field(
        description=(
            "A concise explanation of the most likely root cause."
        )
    )

    supporting_evidence: list[str] = Field(
        description=(
            "Evidence from inspected repository content that supports "
            "the hypothesis."
        )
    )

    contradicting_evidence: list[str] = Field(
        description=(
            "Evidence that weakens or contradicts the hypothesis."
        )
    )

    inferences: list[str] = Field(
            description=(
                "Reasoning derived from the inspected evidence but not "
                "directly stated or demonstrated by repository content."
            )
        )

    missing_evidence: list[str] = Field(
        description=(
            "Important evidence that has not yet been inspected "
            "and would materially improve confidence."
        )
    )


    confidence: Literal[
        "low",
        "medium",
        "high",
    ]


class EvidenceAssessment(BaseModel):
    enough_evidence: bool = Field(
        description=(
            "Whether the currently inspected evidence is sufficient "
            "to produce a grounded root-cause conclusion."
        )
    )

    reason: str = Field(
        description=(
            "Short explanation for why the evidence is or is not sufficient."
        )
    )


class FixPlan(BaseModel):
    summary: str = Field(
        description=(
            "Short summary of the proposed fix."
        )
    )

    files_to_modify: list[str] = Field(
        description=(
            "Known repository files that the inspected evidence directly "
            "establishes will require modification. Do not include merely "
            "plausible implementation locations."
        )
    )

    recommended_changes: list[str] = Field(
        description=(
            "Required behavioral or implementation changes that are directly "
            "supported by inspected evidence. When the exact implementation "
            "location is unresolved, describe the required behavior without "
            "choosing a speculative implementation."
        )
    )

    assumption_dependent_changes: list[str] = Field(
        description=(
            "Possible changes that should only be made if unresolved "
            "assumptions are later confirmed."
        )
    )

    tests_to_add_or_update: list[str] = Field(
        description=(
            "Tests that should be added or updated to validate the fix."
        )
    )

    risks: list[str] = Field(
        description=(
            "Potential regressions, side effects, or implementation risks."
        )
    )

    open_questions: list[str] = Field(
        description=(
            "Important unresolved questions that should be answered "
            "before implementation."
        )
    )

    candidate_files_to_modify: list[str] = Field(
        description=(
            "Known repository files that are plausible modification "
            "locations but are not yet established by the evidence "
            "as definitely requiring changes."
        )
    )

    implementation_confidence: Literal[
        "low",
        "medium",
        "high",
    ]
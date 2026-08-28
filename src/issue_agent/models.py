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

    hypothesis_contradicted: bool = Field(
        description=(
            "Whether directly inspected repository evidence materially "
            "contradicts the current root-cause hypothesis or its proposed "
            "failure mechanism."
        )
    )

    reason: str = Field(
        description=(
            "Short explanation for why the evidence is or is not sufficient."
        )
    )


class ConstraintAnalysis(BaseModel):
    """
    Structured analysis of the constraints, invariants, compatibility needs,
    and risky assumptions that should shape a safe production fix.
    """

    confirmed_invariants: list[str] = Field(
        description=(
            "Constraints or invariants directly supported by inspected "
            "repository evidence and that the final fix must preserve."
        )
    )

    inferred_constraints: list[str] = Field(
        description=(
            "Likely constraints inferred from the inspected evidence or "
            "system design but not yet directly confirmed by repository content."
        )
    )

    compatibility_requirements: list[str] = Field(
        description=(
            "Existing interfaces, workflows, environments, configurations, "
            "or behaviors that the final fix must remain compatible with."
        )
    )

    preservation_requirements: list[str] = Field(
        description=(
            "Files, runtime state, user data, side effects, or existing "
            "behavior that must not be unintentionally removed or broken."
        )
    )

    risky_assumptions: list[str] = Field(
        description=(
            "Assumptions that could make a proposed fix unsafe, incomplete, "
            "or incorrect if they turn out to be false."
        )
    )

    additional_evidence_needed: list[str] = Field(
        description=(
            "Specific repository evidence that should be inspected before "
            "confidently selecting or approving a fix strategy."
        )
    )

    confidence: Literal["low", "medium", "high",]


class FixStrategyEvaluation(BaseModel):
    candidate_strategies: list[str] = Field(
        description=(
            "Distinct plausible fix strategies supported by the current "
            "evidence and constraint analysis."
        )
    )

    rejected_strategies: list[str] = Field(
        description=(
            "Candidate strategies that should not be used because they "
            "violate evidence, compatibility requirements, preservation "
            "requirements, or rely on unsafe assumptions."
        )
    )

    selected_strategy: str = Field(
        description=(
            "The safest and best-supported fix strategy among the "
            "considered candidates."
        )
    )

    selection_reason: str = Field(
        description=(
            "Why the selected strategy is preferred over the rejected "
            "alternatives."
        )
    )

    unresolved_strategy_risks: list[str] = Field(
        description=(
            "Remaining risks or uncertainties that could still affect "
            "the selected strategy."
        )
    )

    confidence: Literal["low", "medium", "high",]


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

    implementation_confidence: Literal["low", "medium", "high",]




class FixPlanAudit(BaseModel):
    unsupported_modification_files: list[str] = Field(
        description=(
            "Files listed as definite modification targets even though "
            "the inspected evidence does not establish that they must change."
        )
    )

    unsupported_implementation_details: list[str] = Field(
        description=(
            "Specific implementation details in the draft plan that are not "
            "supported by inspected repository evidence."
        )
    )

    scope_expansion_issues: list[str] = Field(
        description=(
            "Changes that broaden the fix beyond the reported issue or selected "
            "strategy without sufficient evidence."
        )
    )

    violated_constraints: list[str] = Field(
        description=(
            "Confirmed invariants, compatibility requirements, or preservation "
            "requirements that the draft plan may violate."
        )
    )

    missing_risks_or_questions: list[str] = Field(
        description=(
            "Important unresolved strategy risks or evidence gaps that the draft "
            "plan failed to preserve as risks or open questions."
        )
    )

    confidence_mismatch: str = Field(
        description=(
            "Whether the draft implementation confidence is too high, too low, "
            "or appropriate for the available evidence, with a short reason."
        )
    )

    approved: bool = Field(
        description=(
            "Whether the draft fix plan is sufficiently grounded, scoped, and "
            "constraint-safe to become the final fix plan."
        )
    )

    revision_instructions: list[str] = Field(
        description=(
            "Specific corrections required before the draft fix plan can be "
            "accepted as the final plan."
        )
    )

    needs_more_investigation: bool = Field(
        description=(
            "Whether the draft plan cannot be safely corrected using the "
            "currently inspected evidence and requires additional repository "
            "investigation."
        )
    )

    investigation_requests: list[str] = Field(
        description=(
            "Specific files, symbols, tests, or code paths that should be "
            "investigated before the fix plan is revised."
        )
    )




class PatchProposal(BaseModel):
    target_file: str = Field(
        description=(
            "Repository file that should be modified. "
            "This must be one of the fix plan's confirmed files_to_modify."
        )
    )

    change_summary: str = Field(
        description=(
            "Concise description of the intended code change in this file."
        )
    )

    original_snippet: str = Field(
        description=(
            "Exact source snippet from the target file that should be replaced. "
            "It must match the inspected source verbatim."
        )
    )

    replacement_snippet: str = Field(
        description=(
            "Replacement source snippet implementing only the approved change."
        )
    )

    evidence_basis: list[str] = Field(
        description=(
            "Specific inspected repository evidence and approved fix-plan "
            "requirements that justify this patch."
        )
    )

    risks: list[str] = Field(
        description=(
            "Known risks or uncertainties introduced by this patch."
        )
    )

    confidence: Literal["low", "medium", "high"] = Field(
        description=(
            "Confidence that this exact source replacement is supported "
            "by the inspected evidence and approved fix plan."
        )
    )




class PatchValidation(BaseModel):
    target_allowed: bool = Field(
        description=(
            "Whether the patch modifies only the confirmed target file "
            "from files_to_modify."
        )
    )

    unified_diff_valid: bool = Field(
        description=(
            "Whether the proposed patch is syntactically shaped like a "
            "unified diff with valid file and hunk markers."
        )
    )

    matches_fix_plan: bool = Field(
        description=(
            "Whether the patch implements the approved fix plan without "
            "introducing unrelated behavior."
        )
    )

    preserves_constraints: bool = Field(
        description=(
            "Whether the patch preserves confirmed invariants, compatibility "
            "requirements, and preservation requirements."
        )
    )

    unsupported_changes: list[str] = Field(
        description=(
            "Patch changes that are not justified by inspected evidence "
            "or the approved fix plan."
        )
    )

    scope_violations: list[str] = Field(
        description=(
            "Changes outside the approved file or beyond the intended "
            "fix scope."
        )
    )

    validation_issues: list[str] = Field(
        description=(
            "Any other problems that make the patch unsafe or unsuitable "
            "for application."
        )
    )

    approved: bool = Field(
        description=(
            "Whether the patch proposal is safe enough to proceed to the "
            "next M4 stage. Approval does not itself apply the patch."
        )
    )



class TestExecutionPlan(BaseModel):
    test_targets: list[str] = Field(
        description=(
            "Repository test file paths or test identifiers to execute. "
            "Do not include shell commands, flags, pipes, redirects, or "
            "arbitrary command strings."
        )
    )

    reason: str = Field(
        description=(
            "Why these test targets are the most relevant validation for "
            "the proposed patch and reported issue."
        )
    )

    confidence: Literal["low", "medium", "high"] = Field(
        description=(
            "Confidence that the selected test targets adequately exercise "
            "the behavior changed by the patch."
        )
    )




class PatchEvaluation(BaseModel):
    test_evidence_summary: str = Field(
        description=(
            "Concise interpretation of the observed test execution evidence, "
            "including whether tests passed, failed, timed out, or were skipped."
        )
    )

    behavior_validated: list[str] = Field(
        description=(
            "Specific behaviors that are actually supported as validated by "
            "the available test evidence."
        )
    )

    unvalidated_behavior: list[str] = Field(
        description=(
            "Important behaviors related to the patch that remain unvalidated "
            "by the executed tests."
        )
    )

    regression_risks: list[str] = Field(
        description=(
            "Plausible regressions or compatibility risks that remain after "
            "considering the patch, constraints, and test evidence."
        )
    )

    environment_or_infrastructure_issues: list[str] = Field(
        description=(
            "Failures or limitations caused by the test environment, missing "
            "dependencies, timeout, or infrastructure rather than the patch itself."
        )
    )

    additional_validation_needed: list[str] = Field(
        description=(
            "Specific additional tests or evidence needed before the patch can "
            "be considered well validated."
        )
    )

    patch_validation_confidence: Literal["low", "medium", "high",] = Field(
        description=(
            "Confidence in the patch after considering both the approved fix plan "
            "and the available runtime test evidence."
        )
    )

    ready_for_human_patch_review: bool = Field(
        description=(
            "Whether the available patch and test evidence are strong enough to "
            "advance to human review. This must not mean automatic approval."
        )
    )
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
            "Most likely root cause in at most two concise sentences. "
            "Do not repeat supporting evidence."
        )
    )

    supporting_evidence: list[str] = Field(
        max_length=5,
        description=(
            "Up to 5 concise facts directly established by inspected "
            "repository content. One fact per item."
        )
    )

    contradicting_evidence: list[str] = Field(
        max_length=3,
        description=(
            "Up to 3 concise inspected facts that materially weaken or "
            "contradict the hypothesis. Empty when none exist."
        )
    )

    inferences: list[str] = Field(
        max_length=3,
        description=(
            "Up to 3 concise conclusions inferred from inspected evidence "
            "but not directly demonstrated by repository content."
        )
    )

    missing_evidence: list[str] = Field(
        max_length=3,
        description=(
            "Up to 3 MATERIAL unresolved evidence gaps that could change "
            "the root-cause conclusion. Do not include optional "
            "corroboration."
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


class AuditRequestAssessment(BaseModel):
    request_resolved: bool = Field(
        description=(
            "Whether directly inspected repository evidence answers the "
            "current fix-plan audit investigation request well enough that "
            "the request no longer requires further repository inspection."
        )
    )

    reason: str = Field(
        description=(
            "Short explanation of why the active audit request is or is not "
            "resolved by the inspected evidence."
        )
    )


class ConstraintAnalysis(BaseModel):
    """
    Structured analysis of implementation constraints for a safe fix.
    """

    confirmed_invariants: list[str] = Field(
        default_factory=list,
        max_length=8,
        description=(
            "Directly supported repository invariants the fix must preserve."
        ),
    )

    inferred_constraints: list[str] = Field(
        default_factory=list,
        max_length=6,
        description=(
            "Likely but not directly confirmed constraints."
        ),
    )

    compatibility_requirements: list[str] = Field(
        default_factory=list,
        max_length=6,
        description=(
            "Compatibility requirements grounded in available evidence."
        ),
    )

    preservation_requirements: list[str] = Field(
        default_factory=list,
        max_length=6,
        description=(
            "Existing behavior or state that must not be unintentionally broken."
        ),
    )

    risky_assumptions: list[str] = Field(
        default_factory=list,
        max_length=6,
        description=(
            "Material assumptions that could make the fix unsafe if false."
        ),
    )

    additional_evidence_needed: list[str] = Field(
        default_factory=list,
        max_length=6,
        description=(
            "Specific unresolved repository evidence still needed."
        ),
    )

    confidence: Literal[
        "low",
        "medium",
        "high",
    ]


class FixStrategyEvaluation(BaseModel):
    candidate_strategies: list[str] = Field(
        min_length=2,
        max_length=4,
        description=(
            "Between 2 and 4 genuinely distinct plausible fix strategies "
            "supported by the current evidence and constraint analysis."
        ),
    )

    rejected_strategies: list[str] = Field(
        default_factory=list,
        max_length=4,
        description=(
            "Up to 4 candidate strategies that should not be used because "
            "they violate evidence, compatibility requirements, preservation "
            "requirements, or rely on unsafe assumptions."
        ),
    )

    selected_strategy: str = Field(
        min_length=1,
        description=(
            "The safest and best-supported fix strategy among the considered "
            "candidates. This must never be empty."
        ),
    )

    selection_reason: str = Field(
        min_length=1,
        description=(
            "Concise explanation of why the selected strategy is preferred "
            "over the alternatives. This must never be empty."
        ),
    )

    unresolved_strategy_risks: list[str] = Field(
        default_factory=list,
        max_length=4,
        description=(
            "Up to 4 remaining material risks or uncertainties that could "
            "still affect the selected strategy."
        ),
    )

    confidence: Literal[
        "low",
        "medium",
        "high",
    ]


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




class PatchOccurrenceChoice(BaseModel):
    occurrence_index: int = Field(
        description=(
            "Zero-based index of the matching source occurrence that "
            "corresponds to the approved modification."
        )
    )

    reason: str = Field(
        description=(
            "Concise explanation of why this occurrence is the intended "
            "location for the approved modification."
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

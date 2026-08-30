from operator import add
from typing import Annotated, TypedDict


class IssueAgentState(TypedDict):
    # User input
    repo_url: str
    repo_ref: str
    issue_number: int
    evaluation_mode: bool

    # Issue data
    issue_title: str
    issue_body: str
    issue_comments: list[dict]

    # Repository data
    repo_name: str
    repo_files: list[str]

    # Issue triage
    issue_type: str
    symptoms: list[str]
    expected_behavior: str
    actual_behavior: str
    error_clues: list[str]
    reproduction_clues: list[str]

    # Investigation planning
    investigation_action: str
    investigation_target: str
    investigation_reason: str

    # Latest tool observation
    tool_result: str

    investigation_history: Annotated[list[str], add,]
    evidence_history: Annotated[list[str], add,]
    failed_read_targets: Annotated[list[str], add]
    investigation_round: int
    max_investigation_rounds: int
    last_search_candidate_files: list[str]
    evidence_round: int
    max_evidence_rounds: int

    # Root-cause analysis
    root_cause_hypothesis: str
    supporting_evidence: list[str]
    contradicting_evidence: list[str]
    inferences: list[str]
    missing_evidence: list[str]
    confidence: str
    hypothesis_contradicted: bool

    # Previous root-cause snapshot
    previous_root_cause_hypothesis: str
    previous_supporting_evidence: list[str]
    previous_contradicting_evidence: list[str]
    previous_inferences: list[str]
    previous_missing_evidence: list[str]
    previous_confidence: str

    enough_evidence: bool
    evidence_assessment_reason: str

    investigation_complete: bool
    stop_reason: str

    # Constraint analysis
    confirmed_invariants: list[str]
    inferred_constraints: list[str]
    compatibility_requirements: list[str]
    preservation_requirements: list[str]
    risky_assumptions: list[str]
    additional_constraint_evidence_needed: list[str]
    constraint_confidence: str

    # Fix strategy evaluation
    candidate_fix_strategies: list[str]
    rejected_fix_strategies: list[str]
    selected_fix_strategy: str
    fix_strategy_selection_reason: str
    unresolved_fix_strategy_risks: list[str]
    fix_strategy_confidence: str

    # Fix planning
    fix_summary: str
    files_to_modify: list[str]
    recommended_changes: list[str]
    assumption_dependent_changes: list[str]
    tests_to_add_or_update: list[str]
    fix_risks: list[str]
    open_questions: list[str]
    implementation_confidence: str
    candidate_files_to_modify: list[str]
    inspected_files: Annotated[list[str], add,]

    # Fix plan audit
    unsupported_modification_files: list[str]
    unsupported_implementation_details: list[str]
    scope_expansion_issues: list[str]
    violated_constraints: list[str]
    missing_risks_or_questions: list[str]
    fix_plan_confidence_mismatch: str
    fix_plan_approved: bool
    fix_plan_revision_instructions: list[str]

    # Fix plan revision control
    fix_plan_revision_round: int
    max_fix_plan_revisions: int

    # Fix plan audit escalation
    fix_plan_needs_more_investigation: bool
    fix_plan_investigation_requests: list[str]

    # Fix-plan audit investigation control
    fix_plan_investigation_round: int
    max_fix_plan_investigations: int
    audit_investigation_active: bool
    active_audit_request: str
    resolved_audit_requests: list[str]
    resolved_audit_evidence: list[str]

    # Fix-plan evidence boundary
    fix_plan_blocked: bool
    fix_plan_block_reason: str

    # Patch generation
    patch_target_file: str
    patch_change_summary: str
    generated_patch: str
    patch_evidence_basis: list[str]
    patch_risks: list[str]
    patch_confidence: str
    patch_generation_status: str

    # Patch validation
    patch_target_allowed: bool
    patch_unified_diff_valid: bool
    patch_matches_fix_plan: bool
    patch_preserves_constraints: bool
    patch_unsupported_changes: list[str]
    patch_scope_violations: list[str]
    patch_validation_issues: list[str]
    patch_validation_approved: bool

    # Controlled test planning
    test_targets: list[str]
    test_reason: str
    test_selection_confidence: str

    # Isolated test workspace
    test_workspace_path: str
    test_workspace_status: str
    test_patch_applied: bool

    # Controlled test execution
    test_command: list[str]
    test_exit_code: int
    test_stdout: str
    test_stderr: str
    test_passed: bool
    test_timed_out: bool
    test_execution_status: str
    test_total_count: int
    test_pass_count: int
    test_fail_count: int
    test_error_count: int

    # Patch evaluation / regression analysis
    test_evidence_summary: str
    behavior_validated: list[str]
    unvalidated_behavior: list[str]
    regression_risks: list[str]
    environment_or_infrastructure_issues: list[str]
    additional_validation_needed: list[str]
    patch_validation_confidence: str
    ready_for_human_patch_review: bool

    # Human patch review
    patch_review_decision: str
    patch_review_feedback: str

    # Human fix-plan review
    review_decision: str
    review_feedback: str

    # Workflow status
    status: str

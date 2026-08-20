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

    investigation_round: int
    max_investigation_rounds: int

    # Root-cause analysis
    root_cause_hypothesis: str
    supporting_evidence: list[str]
    contradicting_evidence: list[str]
    inferences: list[str]
    missing_evidence: list[str]
    confidence: str

    enough_evidence: bool
    evidence_assessment_reason: str

    investigation_complete: bool
    stop_reason: str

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

    # Human review
    review_decision: str
    review_feedback: str

    # Workflow status
    status: str
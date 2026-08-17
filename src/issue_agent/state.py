from operator import add
from typing import Annotated, TypedDict


class IssueAgentState(TypedDict):
    # User input
    repo_url: str
    issue_number: int

    # Issue data
    issue_title: str
    issue_body: str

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

    # Workflow status
    status: str
from issue_agent.models import InvestigationDecision
from issue_agent.nodes import investigation


class StubPlanner:
    def invoke(self, prompt):
        return InvestigationDecision(
            action="read_file",
            target="src/core.py",
            reason="Inspect the requested implementation.",
        )


def build_state(inspected_files):
    return {
        "investigation_history": [],
        "repo_files": ["src/core.py"],
        "issue_comments": [],
        "active_audit_request": (
            "Re-read src/core.py for implementation evidence."
        ),
        "audit_investigation_active": True,
        "fix_plan_revision_instructions": [],
        "issue_type": "bug",
        "issue_title": "Example issue",
        "symptoms": [],
        "expected_behavior": "works",
        "actual_behavior": "fails",
        "error_clues": [],
        "reproduction_clues": [],
        "root_cause_hypothesis": "Unknown",
        "supporting_evidence": [],
        "contradicting_evidence": [],
        "missing_evidence": [],
        "confidence": "low",
        "investigation_round": 1,
        "max_investigation_rounds": 6,
        "evidence_round": 1,
        "max_evidence_rounds": 4,
        "review_feedback": "",
        "inspected_files": inspected_files,
        "last_search_candidate_files": [],
        "failed_read_targets": [],
    }


def test_focused_audit_file_can_be_reread_once(monkeypatch):
    monkeypatch.setattr(
        investigation,
        "planner_model",
        StubPlanner(),
    )

    first_reread = investigation.plan_investigation(
        build_state(["src/core.py"])
    )
    second_reread = investigation.plan_investigation(
        build_state(["src/core.py", "src/core.py"])
    )

    assert first_reread["investigation_action"] == "read_file"
    assert first_reread["investigation_target"] == "src/core.py"
    assert second_reread["investigation_action"] == "search_repository"

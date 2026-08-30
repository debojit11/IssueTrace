from issue_agent.routing import (
    route_after_assessment,
    route_after_fix_plan_audit,
    route_after_patch_validation,
)


def test_invalid_patch_does_not_continue_to_tests():
    assert route_after_patch_validation({
        "patch_validation_approved": False,
    }) == "rejected"


def test_exhausted_required_audit_investigation_blocks_plan():
    assert route_after_fix_plan_audit({
        "fix_plan_approved": False,
        "fix_plan_needs_more_investigation": True,
        "fix_plan_investigation_round": 2,
        "max_fix_plan_investigations": 2,
        "fix_plan_revision_round": 0,
        "max_fix_plan_revisions": 2,
    }) == "blocked"


def test_resolved_audit_request_exits_investigation_loop():
    assert route_after_assessment({
        "status": "audit_investigation_resolved",
    }) == "audit_resolved"

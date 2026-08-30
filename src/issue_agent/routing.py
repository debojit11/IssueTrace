from issue_agent.state import IssueAgentState




def route_after_human_review(state: IssueAgentState,):
    decision = state["review_decision"]

    if decision == "approve":
        return "approve"

    if decision == "reject":
        return "reject"

    if decision == "investigate_more":
        return "investigate_more"

    raise ValueError(
        f"Unknown human review decision: {decision}"
    )




def route_after_test_preparation(state: IssueAgentState,):
    if state["test_execution_status"] == "ready":
        return "prepare_workspace"

    return "evaluate"




def route_after_test_workspace(state: IssueAgentState):
    if (state["test_workspace_status"] == "ready" and state["test_patch_applied"]):
        return "execute"

    return "evaluate"





def route_after_assessment(state: IssueAgentState,):
    if state.get("status") == "audit_investigation_resolved":
        return "audit_resolved"

    active_audit_request = state.get("active_audit_request", "",).strip()

    audit_investigation_active = (state.get("audit_investigation_active", False,) and bool(active_audit_request))

    if audit_investigation_active:
        if (state["evidence_round"] >= state["max_evidence_rounds"]):
            return "budget_exhausted"

        if (state["investigation_round"] >= state["max_investigation_rounds"]):
            return "budget_exhausted"

        return "continue"

    if state["enough_evidence"]:
        return "sufficient"

    if (state["evidence_round"] >= state["max_evidence_rounds"]):
        return "budget_exhausted"

    if (state["investigation_round"] >= state["max_investigation_rounds"]):
        return "budget_exhausted"

    return "continue"





def route_after_fix_plan_audit(state: IssueAgentState,):
    if state["fix_plan_approved"]:
        return "approved"

    needs_more_investigation = state["fix_plan_needs_more_investigation"]

    investigation_budget_available = (state["fix_plan_investigation_round"] < state["max_fix_plan_investigations"])

    if (needs_more_investigation and investigation_budget_available):
        return "investigate"

    # Critical evidence-boundary rule:
    #
    # If the auditor still says more investigation is REQUIRED,
    # but all allowed fix-plan investigations have already been
    # consumed, do not attempt to "revise around" missing evidence.
    #
    # Revision cannot substitute for repository evidence.
    if (needs_more_investigation and not investigation_budget_available):
        return "blocked"

    if (state["fix_plan_revision_round"] < state["max_fix_plan_revisions"]):
        return "revise"

    return "budget_exhausted"





def route_after_human_patch_review(state: IssueAgentState):
    decision = state["patch_review_decision"]

    if decision == "approve":
        return "approve"

    if decision == "reject":
        return "reject"

    raise ValueError(f"Unknown human patch review decision: {decision}")




def finish_invalid_patch(state: IssueAgentState):
    print("\n[finish_invalid_patch]")
    print("Patch rejected during validation.")

    return {
        "ready_for_human_patch_review": False,
        "status": "patch_validation_failed",
    }





def route_after_patch_validation(state: IssueAgentState):
    if state["patch_validation_approved"]:
        return "approved"

    return "rejected"

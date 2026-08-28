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
    audit_investigation_active = state.get("audit_investigation_active", False,)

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





def route_after_fix_plan_audit(state: IssueAgentState):
    if state["fix_plan_approved"]:
        return "approved"

    if (state["fix_plan_needs_more_investigation"] and state["fix_plan_investigation_round"] < state["max_fix_plan_investigations"]):
        return "investigate"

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
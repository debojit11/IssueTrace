from langgraph.types import interrupt
from issue_agent.state import IssueAgentState




def human_review(state: IssueAgentState):
    print("\n[human_review]")
    print("Waiting for human review...")

    review = interrupt(
        {
            "type": "fix_plan_review",

            "issue": state["issue_title"],

            "root_cause_hypothesis": (state["root_cause_hypothesis"]),

            "confidence": state["confidence"],

            "enough_evidence": (state["enough_evidence"]),

            "fix_summary": (state["fix_summary"]),

            "recommended_changes": (state["recommended_changes"]),

            "assumption_dependent_changes": (state["assumption_dependent_changes"]),

            "tests": (state["tests_to_add_or_update"]),

            "files_to_modify": (state["files_to_modify"]),

            "candidate_files_to_modify": (state["candidate_files_to_modify"]),

            "allowed_decisions": ["approve", "reject", "investigate_more",],
        }
    )

    print("Human decision:", review["decision"],)

    return {
        "review_decision": review["decision"],
        "review_feedback": review.get("feedback", "",),
        "status": "human_reviewed",
    }





def finish_approved_review(state: IssueAgentState):
    print("\n[finish_review]")
    print("Fix plan approved by human reviewer.")

    return {
        "status": "fix_plan_approved",
    }





def finish_rejected_review(state: IssueAgentState):
    print("\n[finish_review]")
    print("Fix plan rejected by human reviewer.")

    return {
        "status": "fix_plan_rejected",
    }





def human_patch_review(state: IssueAgentState):
    print("\n[human_patch_review]")
    print("Waiting for human patch review...")

    review = interrupt(
        {
            "type": "patch_review",

            "issue": state["issue_title"],

            "patch_target_file": state["patch_target_file"],
            "generated_patch": state["generated_patch"],
            "patch_confidence": state["patch_confidence"],

            "patch_validation_approved": state["patch_validation_approved"],
            "patch_validation_confidence": state["patch_validation_confidence"],

            "test_targets": state["test_targets"],
            "test_command": state["test_command"],
            "test_passed": state["test_passed"],
            "test_timed_out": state["test_timed_out"],
            "test_exit_code": state["test_exit_code"],
            "test_evidence_summary": state["test_evidence_summary"],

            "behavior_validated": state["behavior_validated"],
            "unvalidated_behavior": state["unvalidated_behavior"],
            "regression_risks": state["regression_risks"],
            "environment_or_infrastructure_issues": (state["environment_or_infrastructure_issues"]),
            "additional_validation_needed": (state["additional_validation_needed"]),

            "ready_for_human_patch_review": (state["ready_for_human_patch_review"]),

            "allowed_decisions": ["approve", "reject",],
        }
    )

    print("Human patch decision:", review["decision"])

    return {
        "patch_review_decision": review["decision"],
        "patch_review_feedback": review.get("feedback", ""),
        "status": "patch_human_reviewed",
    }




def finish_patch_approved_review(state: IssueAgentState):
    print("\n[finish_patch_review]")
    print("Patch approved by human reviewer.")

    return {
        "status": "patch_approved",
    }





def finish_patch_rejected_review(state: IssueAgentState):
    print("\n[finish_patch_review]")
    print("Patch rejected by human reviewer.")

    return {
        "status": "patch_rejected",
    }
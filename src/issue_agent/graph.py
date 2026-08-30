from langgraph.graph import StateGraph, START, END

from issue_agent.state import IssueAgentState
from issue_agent.nodes.investigation import (
    triage_issue,
    plan_investigation,
    execute_investigation_tool,
    analyze_root_cause,
    assess_evidence,
    reopen_investigation,
    finish_with_sufficient_evidence,
    finish_audit_investigation,
    finish_due_to_budget,
)
from issue_agent.nodes.constraints import analyze_constraints
from issue_agent.nodes.fix_planning import (
    evaluate_fix_strategies,
    generate_fix_plan,
    audit_fix_plan,
    prepare_fix_plan_revision,
    prepare_audit_investigation,
    finish_fix_plan_blocked,
)
from issue_agent.nodes.patching import (
    generate_patch_proposal,
    validate_patch_proposal,
)
from issue_agent.nodes.testing import (
    plan_tests,
    prepare_test_execution,
    prepare_test_workspace,
    execute_controlled_tests,
)
from issue_agent.nodes.patch_evaluation import evaluate_patch_and_tests
from issue_agent.nodes.review import (human_review,
    finish_approved_review,
    finish_rejected_review,
    human_patch_review,
    finish_patch_approved_review,
    finish_patch_rejected_review,
)
from issue_agent.nodes.loading import (load_issue, load_repository,)
from issue_agent.routing import (
    route_after_test_preparation,
    route_after_human_review,
    route_after_test_workspace,
    route_after_assessment,
    route_after_fix_plan_audit,
    route_after_human_patch_review,
    route_after_patch_validation,
    finish_invalid_patch,
)



builder = StateGraph(IssueAgentState)

builder.add_node("load_issue", load_issue,)

builder.add_node("load_repository", load_repository,)

builder.add_node("triage_issue", triage_issue,)

builder.add_node("plan_investigation", plan_investigation,)

builder.add_node("execute_investigation_tool", execute_investigation_tool,)

builder.add_node("analyze_root_cause", analyze_root_cause,)

builder.add_node("assess_evidence", assess_evidence,)

builder.add_node("finish_with_sufficient_evidence", finish_with_sufficient_evidence,)

builder.add_node("finish_audit_investigation", finish_audit_investigation,)

builder.add_node("finish_due_to_budget", finish_due_to_budget,)

builder.add_node("generate_fix_plan", generate_fix_plan,)

builder.add_node("human_review", human_review,)

builder.add_node("finish_approved_review", finish_approved_review,)

builder.add_node("finish_rejected_review", finish_rejected_review,)

builder.add_node("reopen_investigation", reopen_investigation,)

builder.add_node("analyze_constraints", analyze_constraints)

builder.add_node("evaluate_fix_strategies", evaluate_fix_strategies,)

builder.add_node("audit_fix_plan", audit_fix_plan,)

builder.add_node("prepare_fix_plan_revision", prepare_fix_plan_revision,)

builder.add_node("prepare_audit_investigation", prepare_audit_investigation,)

builder.add_node("generate_patch_proposal", generate_patch_proposal,)

builder.add_node("validate_patch_proposal", validate_patch_proposal,)

builder.add_node("plan_tests", plan_tests)

builder.add_node("prepare_test_execution", prepare_test_execution,)

builder.add_node("prepare_test_workspace", prepare_test_workspace,)

builder.add_node("execute_controlled_tests", execute_controlled_tests,)

builder.add_node("evaluate_patch_and_tests", evaluate_patch_and_tests,)

builder.add_node("human_patch_review", human_patch_review)

builder.add_node("finish_patch_approved_review", finish_patch_approved_review,)

builder.add_node("finish_patch_rejected_review",finish_patch_rejected_review,)

builder.add_node("finish_fix_plan_blocked", finish_fix_plan_blocked)

builder.add_node("route_after_patch_validation", route_after_patch_validation)

builder.add_node("finish_invalid_patch", finish_invalid_patch)


builder.add_edge(
    START,
    "load_issue",
)

builder.add_edge(
    "load_issue",
    "load_repository",
)

builder.add_edge(
    "load_repository",
    "triage_issue",
)

builder.add_edge(
    "triage_issue",
    "plan_investigation",
)

builder.add_edge(
    "plan_investigation",
    "execute_investigation_tool",
)

builder.add_edge(
    "execute_investigation_tool",
    "analyze_root_cause",
)

builder.add_edge(
    "analyze_root_cause",
    "assess_evidence",
)

builder.add_conditional_edges(
    "assess_evidence",
    route_after_assessment,
    {
        "continue": "plan_investigation",
        "sufficient": "finish_with_sufficient_evidence",
        "audit_resolved": "finish_audit_investigation",
        "budget_exhausted": "finish_due_to_budget",
    },
)

builder.add_edge(
    "finish_with_sufficient_evidence",
    "analyze_constraints",
)

builder.add_edge(
    "finish_audit_investigation",
    "analyze_constraints",
)

builder.add_edge(
    "finish_due_to_budget",
    "analyze_constraints",
)

builder.add_edge(
    "analyze_constraints",
    "evaluate_fix_strategies",
)

builder.add_edge(
    "evaluate_fix_strategies",
    "generate_fix_plan",
)

builder.add_edge(
    "generate_fix_plan",
    "audit_fix_plan",
)

builder.add_conditional_edges(
    "audit_fix_plan",
    route_after_fix_plan_audit,
    {
        "approved": "human_review",
        "investigate": "prepare_audit_investigation",
        "revise": "prepare_fix_plan_revision",
        "blocked": "finish_fix_plan_blocked",
        "budget_exhausted": "human_review",
    },
)

builder.add_edge(
    "prepare_audit_investigation",
    "plan_investigation",
)

builder.add_edge(
    "prepare_fix_plan_revision",
    "generate_fix_plan",
)

builder.add_edge(
    "finish_fix_plan_blocked",
    END,
)

builder.add_conditional_edges(
    "human_review",
    route_after_human_review,
    {
        "approve": "finish_approved_review",
        "reject": "finish_rejected_review",
        "investigate_more": "reopen_investigation",
    },
)

builder.add_edge(
    "reopen_investigation",
    "plan_investigation",
)

builder.add_edge(
    "finish_approved_review",
    "generate_patch_proposal",
)

builder.add_edge(
    "generate_patch_proposal",
    "validate_patch_proposal",
)

builder.add_conditional_edges(
    "validate_patch_proposal",
    route_after_patch_validation,
    {
        "approved": "plan_tests",
        "rejected": "finish_invalid_patch",
    },
)

builder.add_edge(
    "finish_invalid_patch",
    END,
)

builder.add_edge(
    "plan_tests",
    "prepare_test_execution",
)

builder.add_conditional_edges(
    "prepare_test_execution",
    route_after_test_preparation,
    {
        "prepare_workspace": "prepare_test_workspace",
        "evaluate": "evaluate_patch_and_tests",
    },
)

builder.add_conditional_edges(
    "prepare_test_workspace",
    route_after_test_workspace,
    {
        "execute": "execute_controlled_tests",
        "evaluate": "evaluate_patch_and_tests",
    },
)

builder.add_edge(
    "execute_controlled_tests",
    "evaluate_patch_and_tests",
)

builder.add_edge(
    "evaluate_patch_and_tests",
    "human_patch_review",
)

builder.add_conditional_edges(
    "human_patch_review",
    route_after_human_patch_review,
    {
        "approve": "finish_patch_approved_review",
        "reject": "finish_patch_rejected_review",
    },
)

builder.add_edge(
    "finish_patch_approved_review",
    END,
)

builder.add_edge(
    "finish_patch_rejected_review",
    END,
)

builder.add_edge(
    "finish_rejected_review",
    END,
)

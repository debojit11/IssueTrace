from langgraph.graph import StateGraph, START, END
from issue_agent.mock_data import (MOCK_ISSUE, MOCK_REPOSITORY,)
from issue_agent.state import IssueAgentState
from issue_agent.llm import model
from issue_agent.models import (IssueTriage, InvestigationDecision)
from issue_agent.tools import (search_repository, read_file, find_tests,)


def load_issue(state: IssueAgentState):
    print("\n[load_issue]")
    print(
        f"Loading issue #{state['issue_number']} "
        f"from {state['repo_url']}"
    )

    return {
        "issue_title": MOCK_ISSUE["title"],
        "issue_body": MOCK_ISSUE["body"],
        "status": "issue_loaded",
    }


def load_repository(state: IssueAgentState):
    print("\n[load_repository]")
    print(
        f"Loading repository metadata for "
        f"{state['repo_url']}"
    )

    return {
        "repo_name": MOCK_REPOSITORY["name"],
        "repo_files": list(MOCK_REPOSITORY["files"].keys()),
        "status": "repository_loaded",
    }


triage_model = model.with_structured_output(
    IssueTriage,
    method="json_schema",
    strict=True,
)


planner_model = model.with_structured_output(
    InvestigationDecision,
    method="json_schema",
    strict=True,
)


def triage_issue(state: IssueAgentState):
    print("\n[triage_issue]")
    print("Analyzing issue...")

    prompt = f"""
You are an issue triage specialist.

Analyze the following GitHub issue.

Do not invent information that is not present in the issue.
If information is missing, use empty lists or say that it
is not explicitly provided.

Issue title:
{state["issue_title"]}

Issue body:
{state["issue_body"]}
"""

    triage = triage_model.invoke(prompt)

    print("Issue type:", triage.issue_type)

    return {
        "issue_type": triage.issue_type,
        "symptoms": triage.symptoms,
        "expected_behavior": triage.expected_behavior,
        "actual_behavior": triage.actual_behavior,
        "error_clues": triage.error_clues,
        "reproduction_clues": triage.reproduction_clues,
        "status": "issue_triaged",
    }


def plan_investigation(state: IssueAgentState):
    print("\n[plan_investigation]")

    history_text = "\n\n".join(state["investigation_history"])

    if not history_text:
        history_text = "No repository evidence has been inspected yet."

    prompt = f"""
You are a software issue investigation planner.

Your job is to choose the SINGLE best next repository
investigation action.

You are investigating this GitHub issue:

Issue type:
{state["issue_type"]}

Title:
{state["issue_title"]}

Symptoms:
{state["symptoms"]}

Expected behavior:
{state["expected_behavior"]}

Actual behavior:
{state["actual_behavior"]}

Error clues:
{state["error_clues"]}

Reproduction clues:
{state["reproduction_clues"]}

Repository files currently known:
{state["repo_files"]}

Evidence already gathered:
{history_text}


Available actions:

1. search_repository
   Use when you need to locate relevant code based on a
   keyword or concept.

   target must be a SHORT search query.

2. find_tests
   Use when you specifically need to locate existing tests.

   target must be a SHORT search query.

3. read_file
   Use only when there is already a specific known file that
   is clearly worth inspecting.

   target must be an EXACT repository file path.


Choose only ONE action.

Do not claim you have inspected code that has not yet been read.
Do not invent filenames outside the known repository file list
when selecting read_file.


Important rules:

- Do not repeat an investigation action unless there is a clear reason.
- Use previous observations to choose the next step.
- Do not claim a root cause yet.
- Choose the next action that will reduce uncertainty the most.
"""

    decision = planner_model.invoke(prompt)

    print(
        "Action:",
        decision.action,
    )

    print(
        "Target:",
        decision.target,
    )

    print(
        "Reason:",
        decision.reason,
    )

    return {
        "investigation_action": decision.action,
        "investigation_target": decision.target,
        "investigation_reason": decision.reason,
        "status": "investigation_planned",
    }


def execute_investigation_tool(state: IssueAgentState,):
    print("\n[execute_investigation_tool]")

    action = state["investigation_action"]
    target = state["investigation_target"]

    print(f"Executing {action}({target!r})")

    if action == "search_repository":
        result = search_repository(target)

    elif action == "find_tests":
        result = find_tests(target)

    elif action == "read_file":
        result = read_file(target)

    else:
        raise ValueError(
            f"Unknown investigation action: {action}"
        )

    observation = (
    f"Action: {action}\n"
    f"Target: {target}\n"
    f"Result:\n{result}"
    )

    return {
    "tool_result": str(result),

    "investigation_history": [observation],

    "investigation_round": (state["investigation_round"] + 1),

    "status": "tool_executed",
    }


def route_after_tool(state: IssueAgentState):
    if (state["investigation_round"] >= state["max_investigation_rounds"]):
        return "stop"

    return "continue"


builder = StateGraph(IssueAgentState)

builder.add_node("load_issue", load_issue,)

builder.add_node("load_repository", load_repository,)

builder.add_node("triage_issue", triage_issue,)

builder.add_node("plan_investigation", plan_investigation,)

builder.add_node("execute_investigation_tool", execute_investigation_tool,)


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

builder.add_conditional_edges(
    "execute_investigation_tool",
    route_after_tool,
    {
        "continue": "plan_investigation",
        "stop": END,
    },
)


graph = builder.compile()
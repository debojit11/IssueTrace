from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt
from issue_agent.mock_data import (MOCK_ISSUE, MOCK_REPOSITORY,)
from issue_agent.state import IssueAgentState
from issue_agent.llm import model
from issue_agent.models import (IssueTriage, InvestigationDecision, RootCauseHypothesis, EvidenceAssessment, FixPlan)
from issue_agent.github_client import (get_issue, get_repository_tree,)
from issue_agent.mcp_client import IssueTraceMCPClient


mcp_client = IssueTraceMCPClient()


def load_issue(state: IssueAgentState):
    print("\n[load_issue]")
    print(
        f"Loading issue #{state['issue_number']} "
        f"from {state['repo_url']}"
    )

    issue = get_issue(state["repo_url"], state["issue_number"],)

    print("Loaded:", issue["title"])

    issue_comments = ([] if state["evaluation_mode"] else issue["comments"])

    if state["evaluation_mode"]:
        print("Evaluation mode: issue comments excluded")

    return {
        "issue_title": issue["title"],
        "issue_body": issue["body"],
        "issue_comments": issue_comments,
        "status": "issue_loaded",
    }


def load_repository(state: IssueAgentState):
    print("\n[load_repository]")

    print(
        f"Loading repository metadata for "
        f"{state['repo_url']}"
    )

    if state["repo_ref"]:
        print("Repository ref:", state["repo_ref"])

    repository = get_repository_tree(state["repo_url"], ref=state["repo_ref"] or None,)

    print("Repository:", repository["name"])
    print("Files discovered:", len(repository["files"]))

    return {
        "repo_name": repository["name"],
        "repo_files": repository["files"],
        "status": "repository_loaded",
    }


triage_model = model.with_structured_output(
    IssueTriage,
    # method="json_schema",
    # strict=True,
)


planner_model = model.with_structured_output(
    InvestigationDecision,
    # method="json_schema",
    # strict=True,
)


root_cause_model = model.with_structured_output(
    RootCauseHypothesis,
    # method="json_schema",
    # strict=True,
)


evidence_model = model.with_structured_output(
    EvidenceAssessment,
    # method="json_schema",
    # strict=True,
)


fix_planner_model = model.with_structured_output(
    FixPlan,
    # method="json_schema",
    # strict=True,
)


def triage_issue(state: IssueAgentState):
    print("\n[triage_issue]")
    print("Analyzing issue...")

    formatted_comments = "\n".join(
    f"- {comment['author']}: {comment['body']}"
    for comment in state["issue_comments"]
    )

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

Issue comments:
{formatted_comments}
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

    repo_file_sample = state["repo_files"][:200]

    formatted_comments = "\n".join(
    f"- {comment['author']}: {comment['body']}"
    for comment in state["issue_comments"]
    )

    prompt = f"""
You are a software issue investigation planner.

Your job is to choose the SINGLE best next repository
investigation action.

You are investigating this GitHub issue:

Issue type:
{state["issue_type"]}

Title:
{state["issue_title"]}

Issue comments:
{formatted_comments}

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

Repository file sample:
{repo_file_sample}

Total repository files:
{len(state["repo_files"])}

Evidence already gathered:
{history_text}

Current root-cause hypothesis:
{state["root_cause_hypothesis"]}

Current supporting evidence:
{state["supporting_evidence"]}

Current contradicting evidence:
{state["contradicting_evidence"]}

Current missing evidence:
{state["missing_evidence"]}

Current confidence:
{state["confidence"]}

Human reviewer feedback:
{state["review_feedback"]}

Files already fully inspected:
{state["inspected_files"]}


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
- Do not select read_file for a file already listed in
  Files already fully inspected. A read_file action returns the
  complete file contents, so reading the same file again provides no
  additional evidence.
- If human reviewer feedback is present, treat it as investigation
  guidance and prioritize actions that address the reviewer’s concern.
- If a file named in Current missing evidence already exists in the known
  repository file list, read that file directly. Do not use
  search_repository merely to rediscover a file whose exact path is already known.

INVESTIGATION ACTION PRIORITY:

1. If a relevant exact file path has already been discovered and has not
   been inspected, use read_file.

2. If Current missing evidence names or strongly implies a file that exists
   in the known repository files, use read_file on the best matching file.

3. If the previous search_repository result contains relevant candidate
   files, inspect the best candidate before performing another search.

4. Only use search_repository when no sufficiently relevant uninspected
   candidate file is currently known.

5. Never perform two consecutive search_repository actions unless the
   previous search produced no useful candidate files.

IMPORTANT INVESTIGATION RULES:

- Search is for DISCOVERY. Reading files is for EVIDENCE.
- If a previous search_repository action returned relevant candidate files,
  do NOT perform another broad repository search unless those candidates
  are clearly insufficient.
- After discovering a relevant file, prefer read_file on the most relevant
  uninspected file.
- If the root-cause analysis explicitly lists a file under missing evidence
  and that file exists in the repository, prioritize read_file for that file.
- Do not repeatedly search for different phrasings of the same concept when
  relevant candidate files have already been discovered.
- A file path returned by search_repository is not evidence about its contents.
  You must read the file before making claims about its implementation.
- Prefer progressing:
  search_repository → read_file → read_file/find_tests
  rather than:
  search_repository → search_repository → search_repository.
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


async def execute_investigation_tool(state: IssueAgentState):
    print("\n[execute_investigation_tool]")

    action = state["investigation_action"]
    target = state["investigation_target"]

    print(f"Executing {action}({target!r})")

    if action == "search_repository":
        mcp_result = await mcp_client.search_repo(repo_url=state["repo_url"], query=target, ref=state["repo_ref"] or None, limit=10,)

        if mcp_result.is_error:
            raise RuntimeError(f"MCP search_repository failed: {mcp_result.content}")

        result = mcp_result.structured_content["result"]

    elif action == "find_tests":
        mcp_result = await mcp_client.find_tests(repo_url=state["repo_url"], query=target, ref=state["repo_ref"] or None,)

        if mcp_result.is_error:
            raise RuntimeError(f"MCP find_tests failed: {mcp_result.content}")

        result = mcp_result.structured_content["result"]

    elif action == "read_file":
        mcp_result = await mcp_client.read_file(repo_url=state["repo_url"], path=target, ref=state["repo_ref"] or None,)

        if not mcp_result.contents:
            raise RuntimeError(f"MCP read_file returned no content for {target}")

        result = mcp_result.contents[0].text

    else:
        raise ValueError(f"Unknown investigation action: {action}")

    observation = (
        f"Action: {action}\n"
        f"Target: {target}\n"
        f"Result:\n{result}"
    )

    updates = {
        "tool_result": str(result),
        "investigation_history": [observation],
        "investigation_round": state["investigation_round"] + 1,
        "status": "tool_executed",
    }

    if action == "read_file":
        updates["inspected_files"] = [target]

    return updates


def analyze_root_cause(state: IssueAgentState):
    print("\n[analyze_root_cause]")

    history_text = "\n\n".join(
        state["investigation_history"]
    )

    formatted_comments = "\n".join(
    f"- {comment['author']}: {comment['body']}"
    for comment in state["issue_comments"]
    )

    prompt = f"""
You are a software root-cause analyst.

Analyze only the evidence that has actually been inspected.

Do not invent repository behavior, stack traces, exceptions,
or implementation details that are not present in the evidence.

GitHub issue:

Title:
{state["issue_title"]}

Issue type:
{state["issue_type"]}

Issue comments:
{formatted_comments}

Symptoms:
{state["symptoms"]}

Expected behavior:
{state["expected_behavior"]}

Actual behavior:
{state["actual_behavior"]}

Evidence gathered so far:

{history_text}

Create the strongest current root-cause hypothesis.

Requirements:

- Supporting evidence must contain ONLY facts directly visible
  in the inspected issue or repository content.
- Do not treat general knowledge about libraries/frameworks as
  repository evidence.
- Put conclusions derived from evidence into the inferences field.
- Do not say a function explicitly raises an exception unless an
  inspected file actually shows that behavior.
- Separate observed evidence from inference.
- Include contradicting evidence if present.
- Explicitly list important missing evidence.
- Use LOW confidence when the mechanism is mostly inferred.
- Use MEDIUM confidence when repository evidence strongly suggests
  the cause but important validation is still missing.
- Use HIGH confidence only when inspected evidence directly establishes
  the failure mechanism with little meaningful uncertainty.
- Issue comments may contain valuable behavioral clues or maintainer
  explanations, but they do not by themselves prove which code path
  implements the behavior. Use inspected repository contents to establish
  the implementation-level root cause.
"""

    analysis = root_cause_model.invoke(prompt)

    print(
        "Hypothesis:",
        analysis.hypothesis,
    )

    print(
        "Confidence:",
        analysis.confidence,
    )

    print(
        "Missing evidence:",
        analysis.missing_evidence,
    )

    return {
        "root_cause_hypothesis": analysis.hypothesis,
        "supporting_evidence": (
            analysis.supporting_evidence
        ),
        "contradicting_evidence": (
            analysis.contradicting_evidence
        ),
        "inferences": analysis.inferences,
        "missing_evidence": (
            analysis.missing_evidence
        ),
        "confidence": analysis.confidence,
        "status": "root_cause_analyzed",
    }


def assess_evidence(state: IssueAgentState):
    print("\n[assess_evidence]")

    prompt = f"""
You are evaluating whether a software issue investigation
has gathered enough evidence to conclude the investigation.

Issue:
{state["issue_title"]}

Current hypothesis:
{state["root_cause_hypothesis"]}

Confidence:
{state["confidence"]}

Supporting evidence:
{state["supporting_evidence"]}

Contradicting evidence:
{state["contradicting_evidence"]}

Missing evidence:
{state["missing_evidence"]}

Determine ONLY whether the evidence itself is sufficient.

Mark enough_evidence as TRUE only when:

- the root-cause hypothesis is grounded in directly inspected
  repository evidence,
- the likely failure mechanism is reasonably established,
- the inspected evidence demonstrates how the suspected code path
  relates to the reported symptom,
- important alternative explanations have been sufficiently ruled out,
- remaining missing evidence is unlikely to materially change
  the conclusion.

Return FALSE when:

- the hypothesis is still primarily an inference,
- a suspected function or calculation has been found but it has not
  been shown to participate in the failing execution or rendering path,
- an important UI, controller, service, model, or data-flow component
  still needs inspection to verify the hypothesis,
- material missing evidence could change the root-cause conclusion.

Do NOT consider investigation round count, investigation budget,
time limits, or whether further investigation is allowed.

Evidence sufficiency and investigation budget are completely separate.

If evidence is insufficient, return enough_evidence=FALSE even if
no additional investigation can be performed.
"""

    assessment = evidence_model.invoke(prompt)

    print(
        "Enough evidence:",
        assessment.enough_evidence,
    )

    print(
        "Reason:",
        assessment.reason,
    )

    return {
        "enough_evidence": assessment.enough_evidence,
        "evidence_assessment_reason": assessment.reason,
        "status": "evidence_assessed",
    }


def finish_with_sufficient_evidence(state: IssueAgentState,):
    print("\n[finish_investigation]")
    print("Stopping: sufficient evidence.")

    return {
        "investigation_complete": True,
        "stop_reason": "sufficient_evidence",
        "status": "investigation_complete",
    }


def finish_due_to_budget(state: IssueAgentState,):
    print("\n[finish_investigation]")
    print(
        "Stopping: investigation budget exhausted "
        "with unresolved evidence gaps."
    )

    return {
        "investigation_complete": True,
        "stop_reason": "budget_exhausted",
        "status": "investigation_inconclusive",
    }


def generate_fix_plan(state: IssueAgentState):
    print("\n[generate_fix_plan]")

    prompt = f"""
You are a senior software engineer preparing an evidence-grounded
fix plan for a GitHub issue.

You must base the plan only on the inspected issue and repository
evidence provided below.

Issue title:
{state["issue_title"]}

Issue type:
{state["issue_type"]}

Symptoms:
{state["symptoms"]}

Expected behavior:
{state["expected_behavior"]}

Actual behavior:
{state["actual_behavior"]}

Current root-cause hypothesis:
{state["root_cause_hypothesis"]}

Evidence genuinely sufficient:
{state["enough_evidence"]}

Confidence:
{state["confidence"]}

Supporting evidence:
{state["supporting_evidence"]}

Inferences:
{state["inferences"]}

Contradicting evidence:
{state["contradicting_evidence"]}

Missing evidence:
{state["missing_evidence"]}

Investigation status:
{state["status"]}

Investigation stop reason:
{state["stop_reason"]}

Known repository files:
{state["repo_files"]}


Planning rules:

- The investigation may be inconclusive. Do not treat the current
  hypothesis as proven when enough_evidence is FALSE.

- Keep the proposed fix narrowly scoped to the reported issue.
  Do not broaden behavior to related cases unless inspected evidence
  shows they require the same change.

- recommended_changes must contain only changes directly justified by
  inspected repository evidence.

- Do not invent new exception classes, abstractions, architectural
  patterns, middleware, helper functions, or APIs unless repository
  evidence establishes that such a pattern already exists or is
  necessary.

- If multiple implementation approaches are possible because important
  code has not been inspected, describe the required behavior rather
  than prescribing one specific implementation.

- Put speculative implementation choices into
  assumption_dependent_changes.

- files_to_modify must contain every repository file that the current
  inspected evidence establishes will require modification, including
  test files when applicable.

- candidate_files_to_modify should contain known repository files that
  are plausible production modification locations but are not yet
  established by the evidence as definitely requiring changes.

- files_to_modify may contain only paths present in repo_files.

- Do not claim a specific third-party exception type unless that behavior
  was directly established by inspected evidence. If it is based on
  library knowledge rather than repository evidence, keep it as an open
  question or assumption.

- Tests should include the reported regression and preservation of
  behavior already demonstrated by existing tests.

- Open questions must preserve unresolved evidence gaps.

- LOW implementation confidence:
  major evidence gaps remain and the implementation location/design is
  uncertain.

- MEDIUM implementation confidence:
  likely affected code is identified but important implementation or
  runtime details remain unverified.

- HIGH implementation confidence:
  inspected evidence establishes both the failure mechanism and the
  appropriate modification point with little meaningful uncertainty.

- When enough_evidence is FALSE, recommended_changes should describe
  the required behavior and confirmed testing requirements. Specific
  production implementation choices belong in
  assumption_dependent_changes unless directly established.

- Do not give multiple speculative implementation alternatives inside
  recommended_changes. Put those alternatives in
  assumption_dependent_changes.

- Do not prescribe try/except placement, new return contracts, exception
  classes, framework utilities, or specific exception types unless the
  inspected repository evidence establishes that design.

- A file being relevant does not automatically mean it must be modified.
  Include a production file in files_to_modify only when current evidence
  establishes that a change in that file is required. If the exact
  modification location is unresolved, preserve that uncertainty instead
  of listing every plausible production file.

- When the exact production modification location is unresolved,
  put plausible production files in candidate_files_to_modify rather
  than files_to_modify.

- A test file may be placed in files_to_modify when the evidence
  directly establishes that a regression test for the reported
  behavior is missing.
"""

    plan = fix_planner_model.invoke(prompt)

    confirmed_files = [
        path
        for path in plan.files_to_modify
        if path in state["repo_files"]
    ]

    candidate_files = [
        path
        for path in plan.candidate_files_to_modify
        if path in state["repo_files"]
    ]

    # If evidence is still insufficient, production-code modification
    # locations are not considered confirmed.
    if not state["enough_evidence"]:
        still_confirmed = []

        for path in confirmed_files:
            if (
                path.startswith("tests/")
                or "/test" in path.lower()
            ):
                still_confirmed.append(path)
            else:
                if path not in candidate_files:
                    candidate_files.append(path)

        confirmed_files = still_confirmed

    print(
        "Fix summary:",
        plan.summary,
    )

    print(
        "Implementation confidence:",
        plan.implementation_confidence,
    )


    return {
        "fix_summary": plan.summary,

        "files_to_modify": confirmed_files,

        "candidate_files_to_modify": candidate_files,

        "recommended_changes": plan.recommended_changes,

        "assumption_dependent_changes": (plan.assumption_dependent_changes),

        "tests_to_add_or_update": (plan.tests_to_add_or_update),

        "fix_risks": plan.risks,

        "open_questions": plan.open_questions,

        "implementation_confidence": (plan.implementation_confidence),

        "status": "fix_plan_generated",
    }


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


def reopen_investigation(state: IssueAgentState):
    print("\n[reopen_investigation]")
    print("Human requested additional investigation.")

    additional_rounds = 2

    return {
        "investigation_complete": False,
        "max_investigation_rounds": (state["investigation_round"] + additional_rounds),
        "status": "investigation_reopened",
    }


def route_after_assessment(state: IssueAgentState,):
    if state["enough_evidence"]:
        return "sufficient"

    if (state["investigation_round"] >= state["max_investigation_rounds"]):
        return "budget_exhausted"

    return "continue"


builder = StateGraph(IssueAgentState)

builder.add_node("load_issue", load_issue,)

builder.add_node("load_repository", load_repository,)

builder.add_node("triage_issue", triage_issue,)

builder.add_node("plan_investigation", plan_investigation,)

builder.add_node("execute_investigation_tool", execute_investigation_tool,)

builder.add_node("analyze_root_cause", analyze_root_cause,)

builder.add_node("assess_evidence", assess_evidence,)

builder.add_node("finish_with_sufficient_evidence", finish_with_sufficient_evidence,)

builder.add_node("finish_due_to_budget", finish_due_to_budget,)

builder.add_node("generate_fix_plan", generate_fix_plan,)

builder.add_node("human_review", human_review,)

builder.add_node("finish_approved_review", finish_approved_review,)

builder.add_node("finish_rejected_review", finish_rejected_review,)

builder.add_node("reopen_investigation", reopen_investigation,)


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
        "budget_exhausted": "finish_due_to_budget",
    },
)

builder.add_edge(
    "finish_with_sufficient_evidence",
    "generate_fix_plan",
)

builder.add_edge(
    "finish_due_to_budget",
    "generate_fix_plan",
)

builder.add_edge(
    "generate_fix_plan",
    "human_review",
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
    END,
)

builder.add_edge(
    "finish_rejected_review",
    END,
)

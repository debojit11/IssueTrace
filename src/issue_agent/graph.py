from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt
from issue_agent.mock_data import (MOCK_ISSUE, MOCK_REPOSITORY,)
from issue_agent.state import IssueAgentState
from issue_agent.llm import model
from issue_agent.models import (IssueTriage, InvestigationDecision, RootCauseHypothesis, EvidenceAssessment, ConstraintAnalysis, 
FixStrategyEvaluation, FixPlan, FixPlanAudit, PatchProposal, PatchValidation, TestExecutionPlan)

from .github_client import materialize_repository_workspace, get_repository_snapshot
from .test_runner import apply_patch_to_workspace, run_pytest_targets
from .patch_utils import build_unified_diff
from issue_agent.github_client import (get_issue, get_repository_tree,)
from issue_agent.mcp_client import IssueTraceMCPClient
import re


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
    method="json_schema",
    strict=True,
)


planner_model = model.with_structured_output(
    InvestigationDecision,
    method="json_schema",
    strict=True,
)


root_cause_model = model.with_structured_output(
    RootCauseHypothesis,
    method="json_schema",
    strict=True,
)


evidence_model = model.with_structured_output(
    EvidenceAssessment,
    method="json_schema",
    strict=True,
)


fix_planner_model = model.with_structured_output(
    FixPlan,
    method="json_schema",
    strict=True,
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

    recent_history = state["investigation_history"][-4:]

    history_parts = []

    for observation in recent_history:
        # Planner only needs enough recent tool context to know
        # what was tried and what candidates were discovered.
        if len(observation) > 4000:
            observation = (
                observation[:4000]
                + "\n...[result truncated for planning]..."
            )

        history_parts.append(observation)

    history_text = "\n\n".join(history_parts)

    if not history_text:
        history_text = "No repository evidence has been inspected yet."

    repo_file_sample = state["repo_files"][:200]

    formatted_comments = "\n".join(
        f"- {comment['author']}: {comment['body']}"
        for comment in state["issue_comments"]
    )

    audit_investigation_context = ""

    if state.get("fix_plan_needs_more_investigation"):
        audit_investigation_context = f"""
Fix-plan audit requested additional repository investigation.

Investigation requests:
{state["fix_plan_investigation_requests"]}

Prior audit feedback:
{state["fix_plan_revision_instructions"]}

Prioritize these evidence gaps before exploring unrelated areas.
"""

    prompt = f"""
You are a software issue investigation planner.

Choose the SINGLE best next repository investigation action.

Issue:
Type: {state["issue_type"]}
Title: {state["issue_title"]}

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

Issue comments:
{formatted_comments}

Repository file sample:
{repo_file_sample}

Total repository files:
{len(state["repo_files"])}

Evidence already gathered:
{history_text}

Current root-cause hypothesis:
{state["root_cause_hypothesis"]}

Supporting evidence:
{state["supporting_evidence"]}

Contradicting evidence:
{state["contradicting_evidence"]}

Missing evidence:
{state["missing_evidence"]}

Confidence:
{state["confidence"]}

Human reviewer feedback:
{state["review_feedback"]}

{audit_investigation_context}

Inspected files:
{state["inspected_files"]}

Candidate files from the most recent repository search:
{state.get("last_search_candidate_files", [])}

Failed read targets:
{state["failed_read_targets"]}


Available actions:

1. search_repository
   Discover relevant code.
   target = short search query.

2. find_tests
   Discover relevant tests.
   target = short search query.

3. read_file
   Inspect one known repository file.
   target = exact repository path.


Rules:

- Choose exactly ONE action.
- Search is for discovery. Reading is for evidence.
- Never claim code was inspected unless read_file succeeded.
- Never invent a read_file path.
- Never read a file already in Inspected files.
- Never retry a path in Failed read targets.
- If a read failed, search for the relevant symbol instead of retrying the path.
- If an exact relevant file path is already known and uninspected, read it.
- If a previous search produced a strong candidate, read that candidate before
  doing another broad search.
- Avoid repeated searches for different phrasings of the same concept.
- Do not perform consecutive search_repository calls unless the previous
  search produced no useful candidate.
- After search_repository produces one or more relevant uninspected candidate
  files, the next repository action should normally be read_file on the best
  candidate. Do not search again merely to refine the same discovery.
- If Missing evidence names a concrete class, search for `class <ClassName>`.
- If Missing evidence names a concrete function or method, search for
  `def <FunctionName>`.
- Prefer exact symbol-definition searches over broad concepts when the
  required symbol is already known.
- If audit investigation requests are present, prioritize them until
  satisfied.
- If human reviewer feedback is present, prioritize it.
- If Candidate files from the most recent repository search contains a
  relevant uninspected file, prefer read_file on the best candidate before
  performing another repository search.

Preferred progression:

search_repository
→ read_file
→ read_file / find_tests

Avoid:

search_repository
→ search_repository
→ search_repository

Choose the action that reduces uncertainty the most.
"""

    decision = planner_model.invoke(prompt)

    # Determine the previous repository action so we can detect
    # unproductive search-to-search behavior.
    last_action = None
    last_target = None

    if state["investigation_history"]:
        last_observation = state["investigation_history"][-1]

        if last_observation.startswith("Action: "):
            lines = last_observation.splitlines()

            for line in lines:
                if line.startswith("Action: "):
                    last_action = (
                        line.removeprefix("Action: ").strip()
                    )

                elif line.startswith("Target: "):
                    last_target = (
                        line.removeprefix("Target: ").strip()
                    )

    # Candidate files discovered by the previous repository search
    # are useful for evidence gathering only if they have not already
    # been inspected and have not previously failed to read.
    usable_search_candidates = [
        path
        for path in state.get("last_search_candidate_files", [])
        if path not in state["inspected_files"]
        and path not in state["failed_read_targets"]
    ]

    # Generic search -> read safeguard.
    #
    # If the previous action was a repository search that discovered
    # usable candidate files, do not allow the planner to immediately
    # perform another repository search. Give it one retry where it
    # must choose the best candidate file to inspect.
    if (
        last_action == "search_repository"
        and decision.action == "search_repository"
        and usable_search_candidates
    ):
        candidate_retry_prompt = prompt + f"""

The previous action was already a repository search and it produced these
uninspected candidate files:

{usable_search_candidates}

Do NOT perform another repository search yet.

Search is discovery; the next step must gather evidence.

Choose exactly ONE read_file action using the most relevant exact path from
the candidate list above.

Select the candidate that most directly addresses the current missing
evidence, audit request, or human-review request.

Do not invent a path and do not choose a file outside that candidate list.
"""

        decision = planner_model.invoke(candidate_retry_prompt)

    # Existing exact-duplicate-search safeguard.
    #
    # This remains useful when the previous search produced no usable
    # candidates, because the candidate-read safeguard above will not
    # trigger in that situation.
    if (
        decision.action == "search_repository"
        and last_action == "search_repository"
        and decision.target.strip().lower()
        == (last_target or "").strip().lower()
    ):
        retry_prompt = prompt + f"""

The proposed action exactly repeats the previous repository search:

search_repository({decision.target!r})

Do not repeat that search.

Choose a different action that reduces uncertainty:
- read a useful candidate file from the previous search, or
- search for a more specific symbol/definition, or
- use find_tests if tests are now the best evidence source.
"""

        decision = planner_model.invoke(retry_prompt)

    print("Action:", decision.action)
    print("Target:", decision.target)
    print("Reason:", decision.reason)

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

        search_candidate_files = []

        for item in result:
            if not isinstance(item, str):
                continue

            lines = item.splitlines()

            if not lines:
                continue

            path = lines[0].strip()

            if (path and path in state["repo_files"] and path not in search_candidate_files):
                search_candidate_files.append(path)

    elif action == "find_tests":
        mcp_result = await mcp_client.find_tests(repo_url=state["repo_url"], query=target, ref=state["repo_ref"] or None,)

        if mcp_result.is_error:
            raise RuntimeError(f"MCP find_tests failed: {mcp_result.content}")

        result = mcp_result.structured_content["result"]

    elif action == "read_file":
        try:
            mcp_result = await mcp_client.read_file(repo_url=state["repo_url"], path=target, ref=state["repo_ref"] or None,)

            if not mcp_result.contents:
                raise RuntimeError(f"MCP read_file returned no content for {target}")

            result = mcp_result.contents[0].text

        except Exception as exc:
            result = (
                f"READ FAILED: {target}\n"
                f"Reason: {type(exc).__name__}: {exc}"
            )

            print(result)
            
            observation = (
                f"Action: {action}\n"
                f"Target: {target}\n"
                f"Result:\n{result}"
            )
            
            return {
                "tool_result": result,
                "investigation_history": [observation],
                "failed_read_targets": [target],
                "investigation_round": ( state["investigation_round"] + 1),
                "status": "tool_failed",
            }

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

    if action == "search_repository":
        updates["last_search_candidate_files"] = search_candidate_files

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


def analyze_constraints(state: IssueAgentState):
    print("\n[analyze_constraints]")

    structured_model = model.with_structured_output(ConstraintAnalysis)

    prompt = f"""
You are analyzing implementation constraints for a software fix.

Your job is NOT to propose the fix yet.

Identify the invariants, compatibility requirements, preservation requirements,
risky assumptions, and missing evidence that must shape a safe production fix.

Important rules:

1. confirmed_invariants may contain only facts supported by:
   - inspected repository file content,
   - inspected tests,
   - the issue body,
   - repository structure actually loaded.

2. Do not put claims from uninspected files, assumed runtime behavior,
   generic best practices, or inferred maintainer intent into
   confirmed_invariants.

3. Put plausible but unverified system constraints into
   inferred_constraints.

4. compatibility_requirements and preservation_requirements must be
   grounded in the available evidence. If they are only plausible,
   phrase them conservatively.

5. risky_assumptions should capture assumptions that could make a fix
   unsafe if false.

6. additional_evidence_needed should name the specific files, tests,
   or runtime behavior that must be inspected before choosing a safe fix.

7. Do not propose the fix.

8. Do not attribute a class, function, or behavior to a file unless that
   file is listed in Inspected files and the supporting evidence names
   that location.

Issue:
Title: {state["issue_title"]}
Body: {state["issue_body"]}

Root-cause hypothesis:
{state["root_cause_hypothesis"]}

Supporting evidence:
{state["supporting_evidence"]}

Contradicting evidence:
{state["contradicting_evidence"]}

Current inferences:
{state["inferences"]}

Missing root-cause evidence:
{state["missing_evidence"]}

Inspected files:
{state["inspected_files"]}
"""

    analysis = structured_model.invoke(prompt)

    print(f"Confirmed invariants: {analysis.confirmed_invariants}")
    print(f"Inferred constraints: {analysis.inferred_constraints}")
    print(f"Compatibility requirements: {analysis.compatibility_requirements}")
    print(f"Preservation requirements: {analysis.preservation_requirements}")
    print(f"Risky assumptions: {analysis.risky_assumptions}")
    print(
        "Additional evidence needed: "
        f"{analysis.additional_evidence_needed}"
    )
    print(f"Constraint confidence: {analysis.confidence}")

    return {
        "confirmed_invariants": analysis.confirmed_invariants,
        "inferred_constraints": analysis.inferred_constraints,
        "compatibility_requirements": analysis.compatibility_requirements,
        "preservation_requirements": analysis.preservation_requirements,
        "risky_assumptions": analysis.risky_assumptions,
        "additional_constraint_evidence_needed": (
            analysis.additional_evidence_needed
        ),
        "constraint_confidence": analysis.confidence,
        "status": "constraints_analyzed",
    }


def evaluate_fix_strategies(state: IssueAgentState):
    print("\n[evaluate_fix_strategies]")

    structured_model = model.with_structured_output(FixStrategyEvaluation)

    prompt = f"""
You are evaluating possible fix strategies for a software regression.

Do not write the final implementation plan yet.

Choose among distinct strategies using the inspected evidence and
constraint analysis.

Root cause:
{state["root_cause_hypothesis"]}

Evidence sufficient:
{state["enough_evidence"]}

Supporting evidence:
{state["supporting_evidence"]}

Confirmed invariants:
{state["confirmed_invariants"]}

Inferred constraints:
{state["inferred_constraints"]}

Compatibility requirements:
{state["compatibility_requirements"]}

Preservation requirements:
{state["preservation_requirements"]}

Risky assumptions:
{state["risky_assumptions"]}

Additional evidence needed:
{state["additional_constraint_evidence_needed"]}

Rules:

1. Consider multiple genuinely different fix strategies.
2. Reject strategies that violate confirmed invariants or preservation requirements.
3. Penalize strategies that rely heavily on unresolved assumptions.
4. Prefer the narrowest strategy that resolves the root cause while preserving compatibility.
5. Do not treat inferred constraints as confirmed facts.
6. If evidence is insufficient to safely choose one strategy, say so and keep confidence low.
7. Do not invent implementation details not supported by inspected evidence.
"""

    evaluation = structured_model.invoke(prompt)

    print(f"Candidate strategies: {evaluation.candidate_strategies}")
    print(f"Rejected strategies: {evaluation.rejected_strategies}")
    print(f"Selected strategy: {evaluation.selected_strategy}")
    print(f"Selection reason: {evaluation.selection_reason}")
    print(f"Unresolved strategy risks: {evaluation.unresolved_strategy_risks}")
    print(f"Strategy confidence: {evaluation.confidence}")

    return {
        "candidate_fix_strategies": evaluation.candidate_strategies,
        "rejected_fix_strategies": evaluation.rejected_strategies,
        "selected_fix_strategy": evaluation.selected_strategy,
        "fix_strategy_selection_reason": evaluation.selection_reason,
        "unresolved_fix_strategy_risks": (
            evaluation.unresolved_strategy_risks
        ),
        "fix_strategy_confidence": evaluation.confidence,
        "status": "fix_strategy_evaluated",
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

    revision_feedback = ""
    if state["fix_plan_revision_round"] > 0:
        revision_feedback = f"""
    Previous audit feedback:
    - Unsupported files: {state["unsupported_modification_files"]}
    - Unsupported details: {state["unsupported_implementation_details"]}
    - Scope issues: {state["scope_expansion_issues"]}
    - Constraint violations: {state["violated_constraints"]}
    - Missing risks/questions: {state["missing_risks_or_questions"]}
    - Confidence mismatch: {state["fix_plan_confidence_mismatch"]}
    - Revision instructions: {state["fix_plan_revision_instructions"]}

    Revise the plan to address this feedback.
    """

    prompt = f"""
You are a senior software engineer preparing an evidence-grounded fix plan.

Use only the inspected repository evidence, constraints, and selected
fix strategy below.

Issue:
{state["issue_title"]}

Root cause:
{state["root_cause_hypothesis"]}

Evidence sufficient:
{state["enough_evidence"]}

Root-cause confidence:
{state["confidence"]}

Supporting evidence:
{state["supporting_evidence"]}

Contradicting evidence:
{state["contradicting_evidence"]}

Missing evidence:
{state["missing_evidence"]}

Inspected files:
{state["inspected_files"]}

Confirmed invariants:
{state["confirmed_invariants"]}

Inferred constraints:
{state["inferred_constraints"]}

Compatibility requirements:
{state["compatibility_requirements"]}

Preservation requirements:
{state["preservation_requirements"]}

Risky assumptions:
{state["risky_assumptions"]}

Selected fix strategy:
{state["selected_fix_strategy"]}

Rejected strategies:
{state["rejected_fix_strategies"]}

Strategy risks:
{state["unresolved_fix_strategy_risks"]}

Strategy confidence:
{state["fix_strategy_confidence"]}

{revision_feedback}

Rules:

- Do not treat the root-cause hypothesis as proven when evidence is insufficient.
- Preserve confirmed invariants, compatibility requirements, and preservation requirements.
- Treat inferred constraints and risky assumptions as uncertain.
- Base the plan on the selected strategy.
- Do not reintroduce rejected strategies without new inspected evidence.
- recommended_changes may contain only behavior justified by inspected evidence.
- Put assumption-dependent implementation details in assumption_dependent_changes.
- files_to_modify may contain only files supported by inspected evidence.
- Use candidate_files_to_modify for plausible but unconfirmed locations.
- Do not invent repository files or implementation details.
- Keep unresolved evidence gaps in open_questions.
- Keep confidence conservative when important evidence is missing.

Keep the structured output concise:
- summary: at most 2 sentences
- at most 5 items per list field
- each list item: at most 2 sentences
- include only information needed for implementation or review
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


def audit_fix_plan(state: IssueAgentState):
    print("\n[audit_fix_plan]")

    structured_model = model.with_structured_output(FixPlanAudit)

    prompt = f"""
You are auditing a draft software fix plan for evidence quality,
scope discipline, and constraint safety.

Do not create a new fix plan yet.

Selected strategy:
{state["selected_fix_strategy"]}

Strategy reason:
{state["fix_strategy_selection_reason"]}

Unresolved strategy risks:
{state["unresolved_fix_strategy_risks"]}

Supporting evidence:
{state["supporting_evidence"]}

Missing evidence:
{state["missing_evidence"]}

Confirmed invariants:
{state["confirmed_invariants"]}

Compatibility requirements:
{state["compatibility_requirements"]}

Preservation requirements:
{state["preservation_requirements"]}

Risky assumptions:
{state["risky_assumptions"]}

Inspected files:
{state["inspected_files"]}

Draft fix plan:

Summary:
{state["fix_summary"]}

Files definitely to modify:
{state["files_to_modify"]}

Candidate files:
{state["candidate_files_to_modify"]}

Recommended changes:
{state["recommended_changes"]}

Assumption-dependent changes:
{state["assumption_dependent_changes"]}

Tests:
{state["tests_to_add_or_update"]}

Risks:
{state["fix_risks"]}

Open questions:
{state["open_questions"]}

Implementation confidence:
{state["implementation_confidence"]}

Rules:

1. A definite modification file must be supported by inspected evidence.
2. Flag implementation details that prescribe behavior in uninspected code.
3. Flag changes that broaden the fix beyond the selected strategy or issue.
4. Flag any conflict with confirmed invariants, compatibility requirements,
   or preservation requirements.
5. Preserve unresolved strategy risks and evidence gaps.
6. Check whether implementation confidence matches the evidence.
7. Approve only if the draft is grounded, narrowly scoped, and safe.
"""

    audit = structured_model.invoke(prompt)

    print("Unsupported modification files:", audit.unsupported_modification_files,)
    print("Unsupported implementation details:", audit.unsupported_implementation_details,)
    print("Scope expansion issues:", audit.scope_expansion_issues,)
    print("Violated constraints:", audit.violated_constraints,)
    print("Missing risks/questions:", audit.missing_risks_or_questions,)
    print("Confidence mismatch:", audit.confidence_mismatch,)
    print("Approved:", audit.approved,)
    print("Revision instructions:", audit.revision_instructions,)
    print("Needs more investigation:", audit.needs_more_investigation,)
    print("Investigation requests:", audit.investigation_requests,)

    return {
        "unsupported_modification_files": (audit.unsupported_modification_files),
        "unsupported_implementation_details": (audit.unsupported_implementation_details),
        "scope_expansion_issues": audit.scope_expansion_issues,
        "violated_constraints": audit.violated_constraints,
        "missing_risks_or_questions": (audit.missing_risks_or_questions),
        "fix_plan_confidence_mismatch": (audit.confidence_mismatch),
        "fix_plan_approved": audit.approved,
        "fix_plan_revision_instructions": (audit.revision_instructions),
        "fix_plan_needs_more_investigation": (audit.needs_more_investigation),
        "fix_plan_investigation_requests": (audit.investigation_requests),
        "status": "fix_plan_audited",
    }


def generate_patch_proposal(state: IssueAgentState):
    print("\n[generate_patch_proposal]")

    confirmed_files = state["files_to_modify"]

    if not confirmed_files:
        print("No confirmed patch target available.")

        return {
            "patch_target_file": "",
            "patch_change_summary": "",
            "generated_patch": "",
            "patch_evidence_basis": [],
            "patch_risks": [],
            "patch_confidence": "low",
            "patch_generation_status": "no_confirmed_patch_target",
            "status": "patch_generation_skipped",
        }

    target_file = confirmed_files[0]

    structured_model = model.with_structured_output(PatchProposal)

    prompt = f"""
You are generating a patch proposal for an approved software fix plan.

Generate a patch for exactly ONE confirmed file.

Confirmed writable files:
{confirmed_files}

Target file:
{target_file}

Approved fix summary:
{state["fix_summary"]}

Recommended changes:
{state["recommended_changes"]}

Assumption-dependent changes:
{state["assumption_dependent_changes"]}

Fix risks:
{state["fix_risks"]}

Open questions:
{state["open_questions"]}

Supporting evidence:
{state["supporting_evidence"]}

Confirmed invariants:
{state["confirmed_invariants"]}

Compatibility requirements:
{state["compatibility_requirements"]}

Preservation requirements:
{state["preservation_requirements"]}

Inspected files:
{state["inspected_files"]}

Rules:

1. target_file must be exactly:
   {target_file}

2. Modify only this file.

3. Do not modify candidate_files_to_modify.

4. Do NOT generate unified-diff syntax.

5. original_snippet must be copied verbatim from the inspected target file.

6. replacement_snippet must contain only the approved modification.

7. Keep the replacement as small as practical. Do not rewrite the whole file.

8. Do not invent unrelated refactors, helpers, APIs, logging, migrations,
   dependencies, or behavior outside the approved fix plan.

9. Preserve all confirmed invariants, compatibility requirements,
   and preservation requirements.

10. If the approved plan does not contain enough evidence to safely write
    an exact source replacement, use low confidence rather than inventing
    implementation details.
"""

    proposal = structured_model.invoke(prompt)

    if proposal.target_file != target_file:
        raise ValueError(
            "Patch proposal targeted an unapproved file: "
            f"{proposal.target_file}"
        )

    snapshot = get_repository_snapshot(state["repo_url"], state["repo_ref"],)

    target_content = snapshot.get(target_file)

    if target_content is None:
        raise ValueError(
            "Confirmed patch target not found in historical snapshot: "
            f"{target_file}"
        )

    original_snippet = proposal.original_snippet

    match_count = target_content.count(original_snippet)

    if match_count == 0:
        raise ValueError("Patch proposal original_snippet does not match the historical target file.")

    if match_count > 1:
        raise ValueError("Patch proposal original_snippet is ambiguous because it appears multiple times in the historical target file.")

    modified_content = target_content.replace(original_snippet, proposal.replacement_snippet, 1,)

    generated_patch = build_unified_diff(target_content, modified_content, target_file,)

    print("Patch target:", proposal.target_file)
    print("Patch confidence:", proposal.confidence)

    return {
        "patch_target_file": proposal.target_file,
        "patch_change_summary": proposal.change_summary,
        "generated_patch": generated_patch,
        "patch_evidence_basis": proposal.evidence_basis,
        "patch_risks": proposal.risks,
        "patch_confidence": proposal.confidence,
        "patch_generation_status": "proposal_generated",
        "status": "patch_proposal_generated",
    }


def validate_patch_structure(patch: str, target_file: str,) -> list[str]:
    issues = []

    if not patch.strip():
        return ["Patch is empty."]

    lines = patch.splitlines()

    expected_old = f"--- a/{target_file}"
    expected_new = f"+++ b/{target_file}"

    if expected_old not in lines:
        issues.append(f"Missing expected old-file header: {expected_old}")

    if expected_new not in lines:
        issues.append(f"Missing expected new-file header: {expected_new}")

    hunk_header_pattern = re.compile(
        r"^@@ -(\d+)(?:,(\d+))? "
        r"\+(\d+)(?:,(\d+))? @@(?: .*)?$"
    )

    hunk_indices = [index for index, line in enumerate(lines) if line.startswith("@@")]

    if not hunk_indices:
        issues.append("Patch does not contain a unified-diff hunk header.")

    for position, hunk_index in enumerate(hunk_indices):
        header = lines[hunk_index]
        match = hunk_header_pattern.fullmatch(header)

        if not match:
            issues.append(
                f"Patch contains invalid unified-diff hunk header: {header!r}")
            continue

        old_count = (int(match.group(2)) if match.group(2) is not None else 1)
        new_count = (int(match.group(4)) if match.group(4) is not None else 1)

        next_hunk_index = (hunk_indices[position + 1] if position + 1 < len(hunk_indices) else len(lines))

        body = lines[hunk_index + 1:next_hunk_index]

        actual_old_count = 0
        actual_new_count = 0

        for line in body:
            if line == "":
                issues.append("Patch contains an unprefixed empty line inside a unified-diff hunk.")
                continue

            prefix = line[0]

            if prefix == " ":
                actual_old_count += 1
                actual_new_count += 1
            elif prefix == "-":
                actual_old_count += 1
            elif prefix == "+":
                actual_new_count += 1
            elif prefix == "\\":
                # Example:
                # \ No newline at end of file
                continue
            else:
                issues.append(f"Patch contains an invalid hunk line prefix: {line!r}")

        if actual_old_count != old_count:
            issues.append(f"Hunk old-line count does not match its header: expected {old_count}, got {actual_old_count}.")

        if actual_new_count != new_count:
            issues.append(f"Hunk new-line count does not match its header: expected {new_count}, got {actual_new_count}.")

    modified_old_files = [line[6:] for line in lines if line.startswith("--- a/")]

    modified_new_files = [line[6:] for line in lines if line.startswith("+++ b/")]

    touched_files = set(modified_old_files + modified_new_files)

    if touched_files != {target_file}:
        issues.append(f"Patch touches files outside the confirmed target: {sorted(touched_files)}")

    return issues


def validate_patch_proposal(state: IssueAgentState):
    print("\n[validate_patch_proposal]")

    structural_issues = validate_patch_structure(state["generated_patch"], state["patch_target_file"],)

    if state["patch_generation_status"] != "proposal_generated":
        print(
            "Patch validation skipped:",
            state["patch_generation_status"],
        )

        return {
            "patch_target_allowed": False,
            "patch_unified_diff_valid": False,
            "patch_matches_fix_plan": False,
            "patch_preserves_constraints": False,
            "patch_unsupported_changes": [],
            "patch_scope_violations": [],
            "patch_validation_issues": [
                "No patch proposal was generated."
            ],
            "patch_validation_approved": False,
            "status": "patch_validation_skipped",
        }

    structured_model = model.with_structured_output(PatchValidation)

    prompt = f"""
You are validating a proposed software patch against an
already-approved fix plan.

Do not rewrite the patch.
Do not propose a different fix.

Confirmed writable files:
{state["files_to_modify"]}

Patch target:
{state["patch_target_file"]}

Approved fix summary:
{state["fix_summary"]}

Recommended changes:
{state["recommended_changes"]}

Assumption-dependent changes:
{state["assumption_dependent_changes"]}

Fix risks:
{state["fix_risks"]}

Open questions:
{state["open_questions"]}

Confirmed invariants:
{state["confirmed_invariants"]}

Compatibility requirements:
{state["compatibility_requirements"]}

Preservation requirements:
{state["preservation_requirements"]}

Patch evidence basis:
{state["patch_evidence_basis"]}

Patch risks:
{state["patch_risks"]}

Proposed patch:
{state["generated_patch"]}

Rules:

1. The patch may modify only the exact confirmed target file.
2. The target must exist in files_to_modify.
3. The patch must be a valid unified diff.
4. The patch must implement only the approved fix plan.
5. Do not approve unrelated refactors, logging, migrations,
   dependencies, API changes, cleanup, or speculative behavior.
6. The patch must preserve confirmed invariants, compatibility
   requirements, and preservation requirements.
7. Unsupported implementation details must be reported explicitly.
8. approved may be true only if all safety checks pass.
"""

    validation = structured_model.invoke(prompt)

    deterministic_structure_valid = not structural_issues

    print("Target allowed:", validation.target_allowed,)
    print("Unified diff valid:", validation.unified_diff_valid,)
    print("Matches fix plan:", validation.matches_fix_plan,)
    print("Preserves constraints:", validation.preserves_constraints,)
    print("Unsupported changes:", validation.unsupported_changes,)
    print("Scope violations:", validation.scope_violations,)
    print("Validation issues:", validation.validation_issues,)
    print("Deterministic structural issues:", structural_issues,)
    final_patch_approved = (validation.approved and deterministic_structure_valid)
    print("Patch approved:", final_patch_approved,)

    return {
        "patch_target_allowed": (validation.target_allowed),
        "patch_unified_diff_valid": (validation.unified_diff_valid and deterministic_structure_valid),
        "patch_matches_fix_plan": (validation.matches_fix_plan),
        "patch_preserves_constraints": (validation.preserves_constraints),
        "patch_unsupported_changes": (validation.unsupported_changes),
        "patch_scope_violations": (validation.scope_violations),
        "patch_validation_issues": (validation.validation_issues + structural_issues),
        "patch_validation_approved": final_patch_approved,
        "status": "patch_validated",
    }




def plan_tests(state: IssueAgentState):
    print("\n[plan_tests]")

    structured_model = model.with_structured_output(TestExecutionPlan)

    prompt = f"""
You are selecting repository tests to validate an already-approved patch proposal.

Your job is to choose WHAT should be tested.

Do NOT generate shell commands.
Do NOT include command-line flags.
Do NOT invent test files that are not present in the repository.
Do NOT select unrelated broad test suites unless narrower relevant tests are unavailable.

Issue:
Title: {state["issue_title"]}

Root-cause hypothesis:
{state["root_cause_hypothesis"]}

Fix summary:
{state["fix_summary"]}

Patch target file:
{state["patch_target_file"]}

Patch change summary:
{state["patch_change_summary"]}

Generated patch:
{state["generated_patch"]}

Tests recommended by the fix plan:
{state["tests_to_add_or_update"]}

Repository files:
{state["repo_files"]}

Inspected files:
{state["inspected_files"]}

Rules:

1. test_targets must contain only exact repository test file paths or
   test identifiers.

2. Never include shell commands such as:
   pytest ...
   python -m pytest ...
   uv run ...
   cd ...
   &&, |, >, or redirects.

3. Prefer tests directly related to the changed behavior.

4. Prefer existing tests already present in the repository.

5. If no suitable existing test is identifiable from the available
   repository evidence, return an empty test_targets list and explain why.

6. Do not invent a test target merely because the fix plan recommends
   adding a new test.

7. The patch has already passed structural and semantic validation.
   Focus only on selecting the safest useful tests for runtime validation.
"""

    plan = structured_model.invoke(prompt)

    print(f"Test targets: {plan.test_targets}")
    print(f"Reason: {plan.reason}")
    print(f"Confidence: {plan.confidence}")

    return {
        "test_targets": plan.test_targets,
        "test_reason": plan.reason,
        "test_selection_confidence": plan.confidence,
        "status": "tests_planned",
    }




def prepare_test_execution(state: IssueAgentState):
    print("\n[prepare_test_execution]")

    if not state["test_targets"]:
        print("No grounded existing test targets selected.")

        return {
            "test_command": [],
            "test_exit_code": -1,
            "test_stdout": "",
            "test_stderr": "",
            "test_passed": False,
            "test_timed_out": False,
            "test_execution_status": "skipped_no_test_targets",
            "status": "test_execution_skipped",
        }

    return {
        "test_execution_status": "ready",
        "status": "tests_ready_for_execution",
    }




def route_after_test_preparation(state: IssueAgentState,):
    if state["test_execution_status"] == "ready":
        return "prepare_workspace"

    return "end"




def prepare_test_workspace(state: IssueAgentState):
    print("\n[prepare_test_workspace]")

    if not state["patch_validation_approved"]:
        print("Patch is not validated. Workspace preparation skipped.")

        return {
            "test_workspace_path": "",
            "test_workspace_status": "skipped_patch_not_validated",
            "test_patch_applied": False,
            "status": "test_workspace_skipped",
        }

    structure_issues = validate_patch_structure(state["generated_patch"], state["patch_target_file"],)

    if structure_issues:
        print("Patch failed structural re-validation.")

        return {
            "test_workspace_path": "",
            "test_workspace_status": "skipped_invalid_patch_structure",
            "test_patch_applied": False,
            "test_execution_status": "skipped_invalid_patch_structure",
            "status": "test_workspace_skipped",
        }

    workspace_path = materialize_repository_workspace(state["repo_url"], state["repo_ref"],)

    apply_patch_to_workspace(workspace_path, state["generated_patch"],)

    print(f"Workspace: {workspace_path}")
    print("Patch applied successfully.")

    return {
        "test_workspace_path": workspace_path,
        "test_workspace_status": "ready",
        "test_patch_applied": True,
        "status": "test_workspace_ready",
    }




def execute_controlled_tests(state: IssueAgentState):
    print("\n[execute_controlled_tests]")

    if not state["test_targets"]:
        print("No test targets available. Execution skipped.")

        return {
            "test_command": [],
            "test_exit_code": -1,
            "test_stdout": "",
            "test_stderr": "",
            "test_passed": False,
            "test_timed_out": False,
            "test_execution_status": "skipped_no_test_targets",
            "status": "test_execution_skipped",
        }

    if not state["test_patch_applied"]:
        print("Patch was not applied to the isolated workspace.")

        return {
            "test_command": [],
            "test_exit_code": -1,
            "test_stdout": "",
            "test_stderr": "",
            "test_passed": False,
            "test_timed_out": False,
            "test_execution_status": "skipped_patch_not_applied",
            "status": "test_execution_skipped",
        }

    if state["test_workspace_status"] != "ready":
        print("Test workspace is not ready.")

        return {
            "test_command": [],
            "test_exit_code": -1,
            "test_stdout": "",
            "test_stderr": "",
            "test_passed": False,
            "test_timed_out": False,
            "test_execution_status": "skipped_workspace_not_ready",
            "status": "test_execution_skipped",
        }

    result = run_pytest_targets(
        workspace_path=state["test_workspace_path"],
        test_targets=state["test_targets"],
        timeout_seconds=120,
    )

    if result["timed_out"]:
        execution_status = "timed_out"
    elif result["passed"]:
        execution_status = "passed"
    else:
        execution_status = "failed"

    print("Command:", result["command"])
    print("Exit code:", result["exit_code"])
    print("Passed:", result["passed"])
    print("Timed out:", result["timed_out"])

    return {
        "test_command": result["command"],
        "test_exit_code": result["exit_code"],
        "test_stdout": result["stdout"],
        "test_stderr": result["stderr"],
        "test_passed": result["passed"],
        "test_timed_out": result["timed_out"],
        "test_execution_status": execution_status,
        "status": "tests_executed",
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



def route_after_test_workspace(state: IssueAgentState,):
    if (state["test_workspace_status"] == "ready" and state["test_patch_applied"]):
        return "execute"

    return "end"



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


def route_after_fix_plan_audit(state: IssueAgentState):
    if state["fix_plan_approved"]:
        return "approved"

    if (state["fix_plan_needs_more_investigation"] and state["fix_plan_investigation_round"] < state["max_fix_plan_investigations"]):
        return "investigate"

    if (state["fix_plan_revision_round"] < state["max_fix_plan_revisions"]):
        return "revise"

    return "budget_exhausted"


def prepare_fix_plan_revision(state: IssueAgentState):
    print("\n[prepare_fix_plan_revision]")

    next_round = state["fix_plan_revision_round"] + 1

    print(
        f"Preparing fix-plan revision "
        f"{next_round}/{state['max_fix_plan_revisions']}"
    )

    return {
        "fix_plan_revision_round": next_round,
        "status": "fix_plan_revision_requested",
    }


def prepare_audit_investigation(state: IssueAgentState):
    print("\n[prepare_audit_investigation]")

    next_round = state["fix_plan_investigation_round"] + 1

    print(
        f"Preparing audit investigation "
        f"{next_round}/{state['max_fix_plan_investigations']}"
    )

    return {
        "fix_plan_investigation_round": next_round,
        "max_investigation_rounds": state["investigation_round"] + 2,
        "review_feedback": ("Fix-plan audit requested additional evidence:\n" + "\n".join(state["fix_plan_investigation_requests"])),
        "status": "fix_plan_investigation_requested",
    }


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

builder.add_edge(
    "validate_patch_proposal",
    "plan_tests",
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
        "end": END,
    },
)

builder.add_conditional_edges(
    "prepare_test_workspace",
    route_after_test_workspace,
    {
        "execute": "execute_controlled_tests",
        "end": END,
    },
)

builder.add_edge(
    "execute_controlled_tests",
    END,
)

builder.add_edge(
    "finish_rejected_review",
    END,
)

from issue_agent.state import IssueAgentState
from issue_agent.llm import model, groq_qwen_model
from issue_agent.models import (IssueTriage, InvestigationDecision, RootCauseHypothesis, EvidenceAssessment,)
from issue_agent.mcp_runtime import mcp_client
import re




triage_model = groq_qwen_model.with_structured_output(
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





def extract_known_repo_paths(texts: list[str], repo_files: list[str],) -> list[str]:
    known_files = set(repo_files)
    discovered_paths = []

    for text in texts:
        candidates = re.findall(
            r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+",
            text,
        )

        for candidate in candidates:
            candidate = candidate.rstrip(".,:;)`]")

            if (candidate in known_files and candidate not in discovered_paths):
                discovered_paths.append(candidate)

    return discovered_paths





def plan_investigation(state: IssueAgentState):
    print("\n[plan_investigation]")

    recent_history = state["investigation_history"][-4:]

    history_parts = []

    for observation in recent_history:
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

    if state.get("audit_investigation_active", False):
        audit_investigation_context = f"""
ACTIVE FIX-PLAN AUDIT INVESTIGATION

The current objective is NOT to re-establish the root cause.
The current objective is to gather the additional repository evidence
requested by the fix-plan auditor.

Investigation requests:
{state["fix_plan_investigation_requests"]}

Audit revision instructions:
{state["fix_plan_revision_instructions"]}

Prioritize these requests over ordinary root-cause missing evidence.
Choose the action that most directly satisfies one of these requests.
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

Investigation budget:
- Tool actions used: {state["investigation_round"]}
- Tool action limit: {state["max_investigation_rounds"]}
- Successful evidence reads used: {state["evidence_round"]}
- Evidence read limit: {state["max_evidence_rounds"]}

Reviewer / investigation feedback:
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
- If a relevant exact file path is already known and uninspected, read it.
- If a search produced relevant uninspected candidate files, read the best
  candidate before searching again.
- Search only when the needed implementation or test file is still unknown.
- Prefer exact symbol-definition searches over broad conceptual searches.
- Actual human reviewer feedback is the highest-priority directive.
- During an active fix-plan audit investigation, the active audit
  investigation requests are the primary evidence-gathering objective.
- If audit investigation requests are active, prioritize those evidence gaps.
- When the tool-action budget is running low, prefer evidence gathering over
  further discovery.
- Do not spend the final available tool action on a broad search when a
  relevant uninspected file is already known.

Choose the action that reduces uncertainty the most.
"""

    decision = planner_model.invoke(prompt)

    inspected_files = {
        path.strip()
        for path in state["inspected_files"]
    }

    failed_read_targets = {
        path.strip()
        for path in state["failed_read_targets"]
    }

    repository_files = {
        path.strip()
        for path in state["repo_files"]
    }

    # Determine the immediately previous repository action.
    last_action = None
    last_target = None

    if state["investigation_history"]:
        last_observation = state["investigation_history"][-1]

        if last_observation.startswith("Action: "):
            for line in last_observation.splitlines():
                if line.startswith("Action: "):
                    last_action = (line.removeprefix("Action: ").strip())

                elif line.startswith("Target: "):
                    last_target = (line.removeprefix("Target: ").strip())

    # Track every repository search already performed.
    previous_search_targets = set()

    for observation in state["investigation_history"]:
        if not observation.startswith("Action: "):
            continue

        action = None
        target = None

        for line in observation.splitlines():
            if line.startswith("Action: "):
                action = (
                    line.removeprefix("Action: ").strip()
                )

            elif line.startswith("Target: "):
                target = (
                    line.removeprefix("Target: ").strip()
                )

        if action == "search_repository" and target:
            previous_search_targets.add(
                target.lower()
            )

    usable_search_candidates = [
        path
        for path in state.get(
            "last_search_candidate_files",
            [],
        )
        if path.strip() in repository_files
        and path.strip() not in inspected_files
        and path.strip() not in failed_read_targets
    ]

    known_evidence_paths = extract_known_repo_paths(
        [
            *state["missing_evidence"],
            *state.get(
                "fix_plan_investigation_requests",
                [],
            ),
            state.get(
                "review_feedback",
                "",
            ),
        ],
        state["repo_files"],
    )

    usable_known_paths = [
        path
        for path in known_evidence_paths
        if path.strip() in repository_files
        and path.strip() not in inspected_files
        and path.strip() not in failed_read_targets
    ]

    # If an exact uninspected repository path is already named
    # by the current evidence gaps or audit/reviewer request,
    # prefer reading it directly.
    if (
        decision.action != "read_file"
        and usable_known_paths
    ):
        decision = InvestigationDecision(
            action="read_file",
            target=usable_known_paths[0],
            reason=(
                "A relevant exact repository path is already named in the "
                "current evidence gaps or reviewer/audit request, so inspect "
                "it directly instead of spending another discovery action."
            ),
        )

    # If the immediately previous action was a repository search,
    # consume one of its ranked candidates before doing more discovery.
    #
    # The planner chooses the best candidate instead of blindly taking
    # candidate #1.
    if (
        last_action == "search_repository"
        and usable_search_candidates
        and not usable_known_paths
    ):
        candidate_selection_prompt = f"""
You are selecting the best file to inspect after a repository search.

Current root-cause hypothesis:
{state["root_cause_hypothesis"]}

Current missing evidence:
{state["missing_evidence"]}

Reviewer / investigation feedback:
{state["review_feedback"]}

Audit investigation requests:
{state.get("fix_plan_investigation_requests", [])}

Previous repository search target:
{last_target}

The previous repository search produced these ranked,
uninspected repository files:

{usable_search_candidates}

Choose exactly ONE read_file action.

Rules:
- target must be one exact path from the candidate list above.
- Do not search again.
- Do not invent a path.
- The previous search target is the primary clue for selecting a file.
- If the search target names a class, function, or method, prefer the file
  that most likely DEFINES that exact symbol over files that merely import,
  call, reference, or parse it.
- Prefer definition/implementation files over import-only references.
- During an active audit investigation, prioritize the audit requests.
- Choose the file that reduces the current evidence gap the most.
"""

        decision = planner_model.invoke(
            candidate_selection_prompt
        )

    # Give the planner one chance to correct an attempted duplicate read.
    if (
        decision.action == "read_file"
        and decision.target.strip() in inspected_files
    ):
        duplicate_read_prompt = f"""
You are correcting an investigation plan.

The proposed file has already been inspected:

{decision.target}

Current missing evidence:
{state["missing_evidence"]}

Current root-cause hypothesis:
{state["root_cause_hypothesis"]}

Known uninspected candidate files:
{usable_search_candidates}

Known exact uninspected evidence paths:
{usable_known_paths}

Choose exactly ONE different action.

Available actions:
- read_file: inspect a different known exact repository path
- search_repository: discover a more specific implementation location
- find_tests: discover relevant tests

Rules:
- Do not read {decision.target} again.
- Do not read any file in this inspected-file list:
  {state["inspected_files"]}
- Prefer a known uninspected exact path when one is available.
- Do not invent a file path.
- Choose the action that most directly addresses the current missing evidence.
"""

        decision = planner_model.invoke(
            duplicate_read_prompt
        )

    # If a repository search just discovered usable files,
    # prevent another immediate search and force evidence gathering.
    if (
        last_action == "search_repository"
        and decision.action == "search_repository"
        and usable_search_candidates
    ):
        candidate_retry_prompt = f"""
You are correcting an investigation plan.

Current missing evidence:
{state["missing_evidence"]}

Current root-cause hypothesis:
{state["root_cause_hypothesis"]}

Reviewer / investigation feedback:
{state["review_feedback"]}

Audit investigation requests:
{state.get("fix_plan_investigation_requests", [])}

The previous repository search produced these uninspected candidate files:

{usable_search_candidates}

Choose exactly ONE read_file action.

Rules:
- target must be one exact path from the candidate list above.
- Do not search again.
- Do not invent a path.
- Prefer definition/implementation files over import-only references.
- Choose the file that most directly addresses the current missing evidence,
  reviewer feedback, or audit request.
"""

        decision = planner_model.invoke(
            candidate_retry_prompt
        )

    # Prevent an exact repository search from being repeated anywhere
    # in the investigation.
    if (
        decision.action == "search_repository"
        and decision.target.strip().lower() in previous_search_targets
    ):
        retry_prompt = f"""
You are correcting an investigation plan.

The proposed repository search has already been performed:

search_repository({decision.target!r})

Current missing evidence:
{state["missing_evidence"]}

Current root-cause hypothesis:
{state["root_cause_hypothesis"]}

Known uninspected candidate files:
{usable_search_candidates}

Known exact uninspected evidence paths:
{usable_known_paths}

Inspected files:
{state["inspected_files"]}

Choose exactly ONE different action.

Available actions:
- read_file: inspect a known exact repository path
- search_repository: search for a more specific, different symbol
- find_tests: discover relevant tests

Rules:
- Do not repeat the previous search query.
- Prefer read_file when a strong known candidate exists.
- Do not read an already inspected file.
- Do not invent a file path.
- Choose the action that most directly reduces the current evidence gap.
"""

        decision = planner_model.invoke(
            retry_prompt
        )

    # Final deterministic validation.
    #
    # Any LLM retry above can itself produce an invalid read decision.
    # Never allow a duplicate, failed, or invented read_file target
    # to escape from the planner.
    if decision.action == "read_file":
        normalized_target = (
            decision.target.strip()
        )

        invalid_read = (
            normalized_target not in repository_files
            or normalized_target in inspected_files
            or normalized_target in failed_read_targets
        )

        if invalid_read:
            fallback_path = None

            if usable_known_paths:
                fallback_path = (
                    usable_known_paths[0]
                )

            elif usable_search_candidates:
                fallback_path = (
                    usable_search_candidates[0]
                )

            if fallback_path:
                decision = InvestigationDecision(
                    action="read_file",
                    target=fallback_path,
                    reason=(
                        "The planner proposed an invalid or already-inspected "
                        "read target. Using a known uninspected repository "
                        "candidate instead."
                    ),
                )

            else:
                fallback_query = (
                    state["missing_evidence"][0]
                    if state["missing_evidence"]
                    else state["issue_title"]
                )

                decision = InvestigationDecision(
                    action="search_repository",
                    target=fallback_query,
                    reason=(
                        "The proposed read target was invalid and no known "
                        "uninspected repository path is available, so further "
                        "discovery is required."
                    ),
                )

    # A retry can also recreate an exact duplicate repository search.
    # Prefer an already-known readable path when possible.
    if (
        decision.action == "search_repository"
        and decision.target.strip().lower() in previous_search_targets
    ):
        fallback_path = None

        if usable_known_paths:
            fallback_path = (
                usable_known_paths[0]
            )

        elif usable_search_candidates:
            fallback_path = (
                usable_search_candidates[0]
            )

        if fallback_path:
            decision = InvestigationDecision(
                action="read_file",
                target=fallback_path,
                reason=(
                    "The proposed repository search was already performed, "
                    "and a known uninspected repository file is available "
                    "for direct evidence gathering."
                ),
            )

    print("Action:", decision.action)
    print("Target:", decision.target)
    print("Reason:", decision.reason)

    return {
        "investigation_action": decision.action,
        "investigation_target": decision.target,
        "investigation_reason": decision.reason,
        "status": "investigation_planned",
    }





def normalize_repository_search_query(query: str) -> str:
    query = query.strip()

    # Leave multi-term/conceptual searches untouched.
    if " " in query:
        return query

    # Only normalize a simple dotted symbol such as:
    # _Option.process
    if query.count(".") != 1:
        return query

    owner, member = query.split(".", 1)

    if not owner or not member:
        return query

    # Treat the left side as a class-like symbol only when it begins
    # with an uppercase character after leading underscores.
    normalized_owner = owner.lstrip("_")

    if (not normalized_owner or not normalized_owner[0].isupper()):
        return query

    return f"class {owner}"





async def execute_investigation_tool(
    state: IssueAgentState,
):
    print("\n[execute_investigation_tool]")

    action = state["investigation_action"]
    requested_target = state["investigation_target"]

    target = requested_target

    if action == "search_repository":
        target = normalize_repository_search_query(
            requested_target
        )

    print(f"Executing {action}({target!r})")

    if (
        action == "search_repository"
        and target != requested_target
    ):
        print(
            "Normalized search query:",
            f"{requested_target!r} -> {target!r}",
        )

    if action == "search_repository":
        mcp_result = await mcp_client.search_repo(
            repo_url=state["repo_url"],
            query=target,
            ref=state["repo_ref"] or None,
            limit=10,
        )

        if mcp_result.is_error:
            raise RuntimeError(
                "MCP search_repository failed: "
                f"{mcp_result.content}"
            )

        result = mcp_result.structured_content[
            "result"
        ]

        search_candidate_files = []

        for item in result:
            if not isinstance(item, str):
                continue

            lines = item.splitlines()

            if not lines:
                continue

            path = lines[0].strip()

            if (
                path
                and path in state["repo_files"]
                and path not in search_candidate_files
            ):
                search_candidate_files.append(
                    path
                )

    elif action == "find_tests":
        mcp_result = await mcp_client.find_tests(
            repo_url=state["repo_url"],
            query=target,
            ref=state["repo_ref"] or None,
        )

        if mcp_result.is_error:
            raise RuntimeError(
                "MCP find_tests failed: "
                f"{mcp_result.content}"
            )

        result = mcp_result.structured_content[
            "result"
        ]

    elif action == "read_file":
        try:
            mcp_result = await mcp_client.read_file(
                repo_url=state["repo_url"],
                path=target,
                ref=state["repo_ref"] or None,
            )

            if not mcp_result.contents:
                raise RuntimeError(
                    "MCP read_file returned no "
                    f"content for {target}"
                )

            result = mcp_result.contents[0].text

        except Exception as exc:
            result = (
                f"READ FAILED: {target}\n"
                f"Reason: "
                f"{type(exc).__name__}: {exc}"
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
                "investigation_round": (state["investigation_round"] + 1),
                "status": "tool_failed",
            }

    else:
        raise ValueError(
            "Unknown investigation action: "
            f"{action}"
        )

    observation_parts = [
        f"Action: {action}",
        f"Target: {target}",
    ]

    if (action == "search_repository" and target != requested_target):
        observation_parts.append(f"Requested target: {requested_target}")

    observation_parts.append(f"Result:\n{result}")

    observation = "\n".join(observation_parts)

    updates = {
        "tool_result": str(result),
        "investigation_history": [observation],
        "investigation_round": (state["investigation_round"] + 1),
        "status": "tool_executed",
    }

    if action == "read_file":
        updates["evidence_history"] = [observation]
        updates["evidence_round"] = (state["evidence_round"] + 1)
        updates["inspected_files"] = [target
        ]

    if action == "search_repository":
        updates["last_search_candidate_files"] = search_candidate_files

    return updates





def analyze_root_cause(state: IssueAgentState):
    print("\n[analyze_root_cause]")

    previous_snapshot = {
        "previous_root_cause_hypothesis": state.get("root_cause_hypothesis", "",),
        "previous_supporting_evidence": state.get("supporting_evidence", [],),
        "previous_contradicting_evidence": state.get("contradicting_evidence", [],),
        "previous_inferences": state.get("inferences", [],),
        "previous_missing_evidence": state.get("missing_evidence", [],),
        "previous_confidence": state.get("confidence", "",),
    }

    latest_observation = (state["investigation_history"][-1] if state["investigation_history"] else "")

    latest_read_evidence = ("No new repository file evidence was inspected in this round.")

    if (latest_observation.startswith("Action: read_file") and state["evidence_history"]):
        latest_read_evidence = state["evidence_history"][-1]

    previous_supporting = "\n".join(
        f"- {item}"
        for item in state.get(
            "supporting_evidence",
            [],
        )
    ) or "None."

    previous_contradicting = "\n".join(
        f"- {item}"
        for item in state.get(
            "contradicting_evidence",
            [],
        )
    ) or "None."

    previous_inferences = "\n".join(
        f"- {item}"
        for item in state.get(
            "inferences",
            [],
        )
    ) or "None."

    previous_missing = "\n".join(
        f"- {item}"
        for item in state.get(
            "missing_evidence",
            [],
        )
    ) or "None."

    formatted_comments = "\n".join(
        f"- {comment['author']}: {comment['body']}"
        for comment in state["issue_comments"]
    )

    prompt = f"""
You are a software root-cause analyst.

Analyze only evidence that has actually been inspected.

The previous analysis state below is a compact record derived from
repository evidence inspected in earlier rounds.

The latest repository read, when present, is provided in FULL.
Do not assume that omitted older source code is unavailable or was
never inspected. Use the previous analysis state to preserve findings
from earlier inspected files.

Do not invent repository behavior, stack traces, exceptions,
or implementation details that are not supported by the inspected
issue or repository evidence.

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

Previous root-cause analysis:

Hypothesis:
{state.get("root_cause_hypothesis", "")}

Supporting evidence:
{previous_supporting}

Contradicting evidence:
{previous_contradicting}

Inferences:
{previous_inferences}

Missing evidence:
{previous_missing}

Confidence:
{state.get("confidence", "")}

Files already inspected:
{state["inspected_files"]}

Latest repository evidence inspected in this round:

{latest_read_evidence}

Update the root-cause analysis using the previous analysis state and
the latest repository evidence.

Requirements:

- Supporting evidence must contain ONLY facts directly visible in
  inspected issue or repository content.
- Previously recorded supporting evidence may be retained when the
  latest evidence does not contradict or invalidate it.
- Do not discard established evidence merely because the full text of
  an older inspected file is not repeated in this prompt.
- The latest successful read_file evidence is provided in full and
  must be examined as a complete file observation.
- Repository search results are discovery, not evidence.
- Do not treat general knowledge about libraries or frameworks as
  repository evidence.
- Put conclusions derived from evidence into the inferences field.
- Do not say a function explicitly raises an exception unless
  inspected repository evidence actually shows that behavior.
- Separate observed evidence from inference.
- Include contradicting evidence when present.
- Explicitly list important missing evidence.
- Do not list a repository file as missing evidence when that exact
  file is already present in Files already inspected.
- Do not list evidence as missing if the previous analysis state
  already records that it was established from inspected repository
  content.
- Use LOW confidence when the mechanism is mostly inferred.
- Use MEDIUM confidence when repository evidence strongly suggests
  the cause but important validation is still missing.
- Use HIGH confidence only when inspected evidence directly
  establishes the failure mechanism with little meaningful
  uncertainty.
- Issue comments may contain valuable behavioral clues or maintainer
  explanations, but they do not by themselves prove which code path
  implements the behavior.
- Preserve the previous root-cause hypothesis when newly inspected
  evidence is compatible with it.
- Do not replace an existing hypothesis merely because newly inspected
  evidence suggests another possible explanation.
- Change the root-cause hypothesis only when newly inspected repository
  evidence directly supports the new mechanism or materially weakens
  the previous mechanism.
- If a new alternative is plausible but not directly established,
  preserve the stronger existing hypothesis and record the alternative
  as an inference, contradicting evidence, or missing evidence.
- A newer hypothesis is not automatically better than an older one.
  Prefer the hypothesis with stronger direct repository evidence.
"""

    analysis = root_cause_model.invoke(prompt)

    # Directly observed evidence should not disappear just because a
    # later model call fails to repeat an older established fact.
    supporting_evidence = list(
        dict.fromkeys(
            [
                *state.get(
                    "supporting_evidence",
                    [],
                ),
                *analysis.supporting_evidence,
            ]
        )
    )

    contradicting_evidence = list(
        dict.fromkeys(
            [
                *state.get(
                    "contradicting_evidence",
                    [],
                ),
                *analysis.contradicting_evidence,
            ]
        )
    )

    # A full successful read means that exact repository file is no
    # longer missing evidence. Remove stale missing-evidence entries
    # that refer only to files already inspected.
    inspected_files = {
        path.strip()
        for path in state["inspected_files"]
    }

    missing_evidence = []

    for item in analysis.missing_evidence:
        referenced_paths = extract_known_repo_paths(
            [item],
            state["repo_files"],
        )

        if (
            referenced_paths
            and all(
                path.strip() in inspected_files
                for path in referenced_paths
            )
        ):
            continue

        missing_evidence.append(item)

    print("Hypothesis:",
        analysis.hypothesis,)

    print("Confidence:",
        analysis.confidence,)

    print("Missing evidence:",
        missing_evidence,)

    return {
        **previous_snapshot,
        "root_cause_hypothesis": analysis.hypothesis,
        "supporting_evidence": supporting_evidence,
        "contradicting_evidence": contradicting_evidence,
        "inferences": analysis.inferences,
        "missing_evidence": missing_evidence,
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
- directly inspected evidence materially contradicts the current
  hypothesis or its proposed failure mechanism.

Do NOT consider investigation round count, investigation budget,
time limits, or whether further investigation is allowed.

Evidence sufficiency and investigation budget are completely separate.

If evidence is insufficient, return enough_evidence=FALSE even if
no additional investigation can be performed.

Set hypothesis_contradicted=TRUE only when directly inspected
repository evidence materially conflicts with the current hypothesis
or failure mechanism.

Do not mark a hypothesis contradicted merely because evidence is
missing or confidence is low.
"""

    assessment = evidence_model.invoke(prompt)

    print("Hypothesis contradicted:",
        assessment.hypothesis_contradicted,)

    print("Enough evidence:",
        assessment.enough_evidence,)

    print("Reason:",
        assessment.reason,)

    restore_previous_hypothesis = (assessment.hypothesis_contradicted and bool(state.get("previous_root_cause_hypothesis", "").strip()))

    updates = {
        "enough_evidence": assessment.enough_evidence,
        "hypothesis_contradicted": assessment.hypothesis_contradicted,
        "evidence_assessment_reason": assessment.reason,
        "status": "evidence_assessed",
    }

    if restore_previous_hypothesis:
        print(
            "Current hypothesis contradicted. "
            "Restoring previous root-cause hypothesis."
        )

        updates.update(
            {
                "root_cause_hypothesis": state["previous_root_cause_hypothesis"],
                "supporting_evidence": state["previous_supporting_evidence"],
                "contradicting_evidence": state["previous_contradicting_evidence"],
                "inferences": state["previous_inferences"],
                "missing_evidence": state["previous_missing_evidence"],
                "confidence": state["previous_confidence"],
            }
        )

    return updates





def reopen_investigation(state: IssueAgentState):
    print("\n[reopen_investigation]")
    print("Human requested additional investigation.")

    additional_rounds = 2

    return {
        "investigation_complete": False,
        "max_investigation_rounds": max(state["max_investigation_rounds"], state["investigation_round"] + additional_rounds,),
        "max_evidence_rounds": max(state["max_evidence_rounds"], state["evidence_round"] + additional_rounds,),
        "status": "investigation_reopened",
    }





def finish_with_sufficient_evidence(state: IssueAgentState,):
    print("\n[finish_investigation]")
    print("Stopping: sufficient evidence.")

    return {
        "investigation_complete": True,
        "audit_investigation_active": False,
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
        "audit_investigation_active": False,
        "stop_reason": "budget_exhausted",
        "status": "investigation_inconclusive",
    }

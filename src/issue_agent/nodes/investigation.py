from issue_agent.state import IssueAgentState
from issue_agent.llm import model
from issue_agent.models import (IssueTriage, InvestigationDecision, RootCauseHypothesis, EvidenceAssessment,AuditRequestAssessment)
from issue_agent.mcp_runtime import mcp_client
import re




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


root_cause_model = model.bind(max_completion_tokens=3072,).with_structured_output(
    RootCauseHypothesis,
    method="json_schema",
    strict=True,
)


evidence_model = model.with_structured_output(
    EvidenceAssessment,
    method="json_schema",
    strict=True,
)


audit_request_model = model.with_structured_output(
    AuditRequestAssessment,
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




def extract_audit_symbols(requests: list[str]) -> list[str]:
    symbols = []

    patterns = [
        r"`([A-Za-z_][A-Za-z0-9_.]*)`",
        r"'([A-Za-z_][A-Za-z0-9_.]*)'",
    ]

    for request in requests:
        for pattern in patterns:
            for symbol in re.findall(pattern, request):
                if symbol not in symbols:
                    symbols.append(symbol)

    return symbols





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
        history_text = (
            "No repository evidence has been inspected yet."
        )

    repo_file_sample = state["repo_files"][:200]

    formatted_comments = "\n".join(
        f"- {comment['author']}: {comment['body']}"
        for comment in state["issue_comments"]
    )

    active_audit_request = state.get(
        "active_audit_request",
        "",
    ).strip()

    audit_investigation_context = ""

    if (
        state.get("audit_investigation_active", False)
        and active_audit_request
    ):
        audit_investigation_context = f"""
ACTIVE FIX-PLAN AUDIT INVESTIGATION

The current objective is NOT to re-establish the root cause.
The current objective is to gather repository evidence for ONE specific
fix-plan audit or reviewer request.

Current active request:
{active_audit_request}

Audit revision instructions:
{state["fix_plan_revision_instructions"]}

Focus ONLY on the current active request.
Do not investigate unrelated questions until this one is resolved.
Choose the action that most directly answers this request.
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
- Never read a file already in Inspected files unless the current active
  reviewer/audit request explicitly names that exact repository path and
  asks for new evidence from it.
- Never retry a path in Failed read targets.
- If a relevant exact file path is already known and uninspected, read it.
- If the active reviewer/audit request explicitly names an exact repository
  file and asks for new implementation evidence, that file may be re-read
  even if it was inspected earlier for a different question.
- If a search produced relevant uninspected candidate files, read the best
  candidate before searching again.
- Search only when the needed implementation or test file is still unknown.
- Prefer exact symbol-definition searches over broad conceptual searches.
- Actual human reviewer feedback is the highest-priority directive.
- During an active fix-plan audit/reviewer investigation, focus only on the
  current active request.
- Do not investigate other requests while an active request exists.
- When the tool-action budget is running low, prefer evidence gathering over
  further discovery.
- Do not spend the final available tool action on a broad search when a
  relevant repository file is already known.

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
        last_observation = (
            state["investigation_history"][-1]
        )

        if last_observation.startswith("Action: "):
            for line in last_observation.splitlines():
                if line.startswith("Action: "):
                    last_action = (
                        line.removeprefix(
                            "Action: "
                        ).strip()
                    )

                elif line.startswith("Target: "):
                    last_target = (
                        line.removeprefix(
                            "Target: "
                        ).strip()
                    )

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
                    line.removeprefix(
                        "Action: "
                    ).strip()
                )

            elif line.startswith("Target: "):
                target = (
                    line.removeprefix(
                        "Target: "
                    ).strip()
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

    # Extract explicitly named symbols only from the current active
    # request, not from every request at once.
    audit_symbols = []

    if (
        state.get("audit_investigation_active", False)
        and active_audit_request
    ):
        audit_symbols = extract_audit_symbols(
            [active_audit_request]
        )

    # If an audit-specific symbol search points back to an
    # already-inspected file, allow one targeted reread.
    audit_reread_target = None

    last_search_was_for_audit_symbol = (
        last_action == "search_repository"
        and last_target is not None
        and any(
            last_target.lower() == symbol.lower()
            for symbol in audit_symbols
        )
    )

    if last_search_was_for_audit_symbol:
        for path in state.get(
            "last_search_candidate_files",
            [],
        ):
            normalized_path = path.strip()

            if (
                normalized_path in repository_files
                and normalized_path in inspected_files
                and state["inspected_files"].count(normalized_path) == 1
                and normalized_path
                not in failed_read_targets
            ):
                audit_reread_target = normalized_path
                break

    audit_request_paths = []

    if (
        state.get("audit_investigation_active", False)
        and active_audit_request
    ):
        audit_request_paths = [
            active_audit_request
        ]

    known_evidence_paths = extract_known_repo_paths(
        [
            *state["missing_evidence"],
            *audit_request_paths,
            state.get(
                "review_feedback",
                "",
            ),
        ],
        state["repo_files"],
    )

    # A focused human/audit request may explicitly name a file
    # that was previously inspected for a different purpose.
    #
    # In that case, allow a targeted reread of that exact file.
    explicit_request_reread_target = None

    if (
        state.get("audit_investigation_active", False)
        and active_audit_request
    ):
        active_request_paths = (
            extract_known_repo_paths(
                [active_audit_request],
                state["repo_files"],
            )
        )

        for path in active_request_paths:
            normalized_path = path.strip()

            if (
                normalized_path in repository_files
                and normalized_path in inspected_files
                and state["inspected_files"].count(normalized_path) == 1
                and normalized_path
                not in failed_read_targets
            ):
                explicit_request_reread_target = (
                    normalized_path
                )
                break

    usable_known_paths = [
        path
        for path in known_evidence_paths
        if path.strip() in repository_files
        and path.strip() not in inspected_files
        and path.strip() not in failed_read_targets
    ]

    unresolved_audit_symbols = [
        symbol
        for symbol in audit_symbols
        if symbol.lower()
        not in previous_search_targets
    ]

    # Highest-priority focused behavior:
    # if the active reviewer/audit request explicitly names an exact
    # repository file, reread that file for the new question.
    if explicit_request_reread_target is not None:
        already_reread_immediately = (
            last_action == "read_file"
            and last_target
            == explicit_request_reread_target
        )

        if not already_reread_immediately:
            decision = InvestigationDecision(
                action="read_file",
                target=(
                    explicit_request_reread_target
                ),
                reason=(
                    "The current focused reviewer/audit "
                    "request explicitly names "
                    f"`{explicit_request_reread_target}` "
                    "and asks for new evidence from its "
                    "implementation. Re-read that file "
                    "for the current request even though "
                    "it was inspected earlier for a "
                    "different question."
                ),
            )

    # During focused audit/reviewer investigation, an explicitly
    # named code symbol is a direct evidence request.
    #
    # Do not perform this symbol search if the request already
    # explicitly named a file that can be reread.
    if (
        explicit_request_reread_target is None
        and unresolved_audit_symbols
        and not usable_known_paths
        and last_action != "search_repository"
    ):
        audit_symbol = unresolved_audit_symbols[0]

        decision = InvestigationDecision(
            action="search_repository",
            target=audit_symbol,
            reason=(
                "The current active fix-plan audit/reviewer "
                "request explicitly requires evidence "
                f"about `{audit_symbol}`. Locate that "
                "symbol directly before investigating "
                "secondary evidence."
            ),
        )

    # If an exact uninspected repository path is already named by
    # the current evidence gaps or active request, read it.
    if (
        explicit_request_reread_target is None
        and decision.action != "read_file"
        and usable_known_paths
    ):
        decision = InvestigationDecision(
            action="read_file",
            target=usable_known_paths[0],
            reason=(
                "A relevant exact repository path is "
                "already named in the current evidence "
                "gaps or active reviewer/audit request, "
                "so inspect it directly instead of "
                "spending another discovery action."
            ),
        )

    # An audit-specific symbol search may legitimately point to
    # a file inspected earlier for a different purpose.
    if (
        explicit_request_reread_target is None
        and audit_reread_target is not None
    ):
        decision = InvestigationDecision(
            action="read_file",
            target=audit_reread_target,
            reason=(
                "The current active fix-plan audit/reviewer "
                "request targets a specific symbol, and "
                "the repository search located that symbol "
                "in a file inspected earlier for a "
                "different purpose. Re-read that file to "
                "gather the newly requested evidence."
            ),
        )

    # If the immediately previous action was a repository search,
    # consume one of its ranked candidates before doing more
    # discovery.
    if (
        explicit_request_reread_target is None
        and last_action == "search_repository"
        and usable_search_candidates
        and not usable_known_paths
        and audit_reread_target is None
    ):
        candidate_selection_prompt = f"""
You are selecting the best file to inspect after a repository search.

Current root-cause hypothesis:
{state["root_cause_hypothesis"]}

Current missing evidence:
{state["missing_evidence"]}

Reviewer / investigation feedback:
{state["review_feedback"]}

Current active audit/reviewer request:
{active_audit_request}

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
- During an active audit/reviewer investigation, focus only on the current
  active request.
- Choose the file that most directly answers that request.
"""

        decision = planner_model.invoke(
            candidate_selection_prompt
        )

    # Give the planner one chance to correct an attempted duplicate
    # read.
    #
    # Audit-specific and explicit-request rereads are exempt.
    if (
        decision.action == "read_file"
        and decision.target.strip()
        in inspected_files
        and decision.target.strip()
        not in {
            audit_reread_target,
            explicit_request_reread_target,
        }
    ):
        duplicate_read_prompt = f"""
You are correcting an investigation plan.

The proposed file has already been inspected:

{decision.target}

Current missing evidence:
{state["missing_evidence"]}

Current root-cause hypothesis:
{state["root_cause_hypothesis"]}

Current active audit/reviewer request:
{active_audit_request}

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
- During active audit/reviewer investigation, focus only on:
  {active_audit_request}
- Choose the action that most directly addresses that request.
"""

        decision = planner_model.invoke(
            duplicate_read_prompt
        )

    # If a repository search just discovered usable files,
    # prevent another immediate search and force evidence gathering.
    if (
        explicit_request_reread_target is None
        and last_action == "search_repository"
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

Current active audit/reviewer request:
{active_audit_request}

The previous repository search produced these uninspected candidate files:

{usable_search_candidates}

Choose exactly ONE read_file action.

Rules:
- target must be one exact path from the candidate list above.
- Do not search again.
- Do not invent a path.
- Prefer definition/implementation files over import-only references.
- During active audit/reviewer investigation, focus only on the current
  active request.
- Choose the file that most directly answers that request.
"""

        decision = planner_model.invoke(
            candidate_retry_prompt
        )

    # Prevent an exact repository search from being repeated anywhere
    # in the investigation.
    if (
        explicit_request_reread_target is None
        and decision.action == "search_repository"
        and decision.target.strip().lower()
        in previous_search_targets
    ):
        retry_prompt = f"""
You are correcting an investigation plan.

The proposed repository search has already been performed:

search_repository({decision.target!r})

Current missing evidence:
{state["missing_evidence"]}

Current root-cause hypothesis:
{state["root_cause_hypothesis"]}

Current active audit/reviewer request:
{active_audit_request}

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
- Do not read an already inspected file unless the active request explicitly
  requires rereading that exact file for new evidence.
- Do not invent a file path.
- During active audit/reviewer investigation, focus only on:
  {active_audit_request}
- Choose the action that most directly reduces uncertainty about that request.
"""

        decision = planner_model.invoke(
            retry_prompt
        )

    # Final deterministic validation.
    #
    # Any LLM retry above can itself produce an invalid read decision.
    # Never allow a duplicate, failed, or invented read_file target
    # to escape from the planner unless it is one of the explicitly
    # allowed focused rereads.
    if decision.action == "read_file":
        normalized_target = (
            decision.target.strip()
        )

        is_allowed_audit_reread = (
            (
                audit_reread_target is not None
                and normalized_target
                == audit_reread_target
            )
            or (
                explicit_request_reread_target
                is not None
                and normalized_target
                == explicit_request_reread_target
            )
        )

        invalid_read = (
            normalized_target
            not in repository_files
            or (
                normalized_target
                in inspected_files
                and not is_allowed_audit_reread
            )
            or normalized_target
            in failed_read_targets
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
                        "The planner proposed an invalid "
                        "or already-inspected read target. "
                        "Using a known uninspected repository "
                        "candidate instead."
                    ),
                )

            else:
                fallback_query = (
                    active_audit_request
                    if (
                        state.get(
                            "audit_investigation_active",
                            False,
                        )
                        and active_audit_request
                    )
                    else (
                        state["missing_evidence"][0]
                        if state["missing_evidence"]
                        else state["issue_title"]
                    )
                )

                decision = InvestigationDecision(
                    action="search_repository",
                    target=fallback_query,
                    reason=(
                        "The proposed read target was "
                        "invalid and no known uninspected "
                        "repository path is available, so "
                        "further discovery is required."
                    ),
                )

    # A retry can also recreate an exact duplicate repository search.
    # Prefer an already-known readable path when possible.
    if (
        explicit_request_reread_target is None
        and decision.action == "search_repository"
        and decision.target.strip().lower()
        in previous_search_targets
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
                    "The proposed repository search was "
                    "already performed, and a known "
                    "uninspected repository file is "
                    "available for direct evidence "
                    "gathering."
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
        "previous_root_cause_hypothesis": state.get(
            "root_cause_hypothesis",
            "",
        ),
        "previous_supporting_evidence": state.get(
            "supporting_evidence",
            [],
        ),
        "previous_contradicting_evidence": state.get(
            "contradicting_evidence",
            [],
        ),
        "previous_inferences": state.get(
            "inferences",
            [],
        ),
        "previous_missing_evidence": state.get(
            "missing_evidence",
            [],
        ),
        "previous_confidence": state.get(
            "confidence",
            "",
        ),
    }

    latest_observation = (
        state["investigation_history"][-1]
        if state["investigation_history"]
        else ""
    )

    latest_read_evidence = (
        "No new repository file was successfully read in this round."
    )

    if (
        latest_observation.startswith("Action: read_file")
        and state["evidence_history"]
    ):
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
    ) or "None."

    prompt = f"""
Task: Update the current software root-cause assessment using inspected
repository evidence only.

Return only the structured result required by the schema.

OUTPUT LIMITS
- Hypothesis: at most 2 concise sentences.
- Supporting evidence: at most 5 items.
- Contradicting evidence: at most 3 items.
- Inferences: at most 3 items.
- Missing evidence: at most 3 MATERIAL gaps.
- Each list item must be concise.
- Do not repeat the same fact across fields.
- Do not provide commentary outside the structured result.

EVIDENCE RULES
- read_file content is evidence.
- Repository search results are discovery, not evidence.
- Preserve previously established evidence unless new inspected evidence
  contradicts it.
- Separate directly observed facts from inference.
- Do not invent repository behavior, exceptions, stack traces, or code.
- Do not mark an already inspected file as missing evidence.
- Missing evidence must be material enough that it could change the
  root-cause conclusion.
- Optional corroboration is not missing evidence.

HYPOTHESIS STABILITY
- Preserve the previous hypothesis only while it remains the best-supported
  explanation of the inspected evidence.
- When the latest inspected evidence directly establishes a concrete defect
  that explains the reported symptom, replace an earlier inferred mechanism.
- Better direct evidence does not need to literally contradict the previous
  hypothesis before it can replace it.
- A plausible alternative without direct support belongs in inferences or
  missing evidence, not as a replacement hypothesis.

CONFIDENCE
- low: mechanism is mostly inferred.
- medium: evidence strongly suggests the mechanism but a material gap remains.
- high: inspected evidence establishes the failure mechanism with little
  meaningful uncertainty.

ISSUE

Title:
{state["issue_title"]}

Type:
{state["issue_type"]}

Symptoms:
{state["symptoms"]}

Expected behavior:
{state["expected_behavior"]}

Actual behavior:
{state["actual_behavior"]}

Issue comments:
{formatted_comments}

PREVIOUS ASSESSMENT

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

LATEST REPOSITORY READ

{latest_read_evidence}

Update the assessment now.
"""

    analysis = root_cause_model.invoke(prompt)

    # Preserve established direct evidence even when a later model call
    # does not repeat every older fact.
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

    inspected_files = {
        path.strip()
        for path in state["inspected_files"]
        if path.strip()
    }

    # Remove stale missing-evidence entries that refer only to files
    # that have already been successfully inspected.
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
        missing_evidence,
    )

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
- material missing evidence could change the root-cause conclusion,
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

    print(
        "Hypothesis contradicted:",
        assessment.hypothesis_contradicted,
    )

    print(
        "Enough evidence:",
        assessment.enough_evidence,
    )

    print(
        "Reason:",
        assessment.reason,
    )

    restore_previous_hypothesis = (
        assessment.hypothesis_contradicted
        and bool(
            state.get(
                "previous_root_cause_hypothesis",
                "",
            ).strip()
        )
    )

    updates = {
        "enough_evidence": (
            assessment.enough_evidence
        ),
        "hypothesis_contradicted": (
            assessment.hypothesis_contradicted
        ),
        "evidence_assessment_reason": (
            assessment.reason
        ),
        "status": "evidence_assessed",
    }

    if restore_previous_hypothesis:
        print(
            "Current hypothesis contradicted. "
            "Restoring previous root-cause hypothesis."
        )

        updates.update(
            {
                "root_cause_hypothesis": (
                    state[
                        "previous_root_cause_hypothesis"
                    ]
                ),
                "supporting_evidence": (
                    state[
                        "previous_supporting_evidence"
                    ]
                ),
                "contradicting_evidence": (
                    state[
                        "previous_contradicting_evidence"
                    ]
                ),
                "inferences": (
                    state["previous_inferences"]
                ),
                "missing_evidence": (
                    state[
                        "previous_missing_evidence"
                    ]
                ),
                "confidence": (
                    state["previous_confidence"]
                ),
            }
        )

    active_audit_request = state.get(
        "active_audit_request",
        "",
    ).strip()

    should_assess_audit_request = (
        state.get(
            "audit_investigation_active",
            False,
        )
        and bool(active_audit_request)
        and state.get(
            "investigation_action"
        )
        == "read_file"
        and not state.get(
            "tool_result",
            "",
        ).startswith(
            "READ FAILED:"
        )
    )

    if should_assess_audit_request:
        latest_read_evidence = (
            state["evidence_history"][-1]
            if state["evidence_history"]
            else state["tool_result"]
        )

        audit_prompt = f"""
You are evaluating ONE fix-plan audit investigation request.

Current audit request:
{active_audit_request}

The latest successful repository read produced this evidence:

{latest_read_evidence}

Current root-cause hypothesis:
{state["root_cause_hypothesis"]}

Supporting evidence already established:
{state["supporting_evidence"]}

Determine ONLY whether the current audit request has now been answered
by directly inspected repository evidence.

Mark request_resolved=TRUE only when the inspected evidence directly
answers the material question in the audit request.

Examples:

- If the request asks how a specific function behaves, the evidence must
  actually expose enough of that function's implementation to answer it.
- If the request asks whether a value is populated or transformed, the
  evidence must show the relevant assignment, construction, parsing, or
  data flow.
- If the request asks how a downstream consumer handles an input, evidence
  from an upstream producer alone is not sufficient.

A successful file read by itself does NOT mean the request is resolved.

Related code, indirect evidence, or merely locating the requested symbol
is not sufficient when the requested behavior remains unknown.

Do not evaluate overall root-cause sufficiency here.
Evaluate only the current audit request.
"""

        audit_assessment = (audit_request_model.invoke(audit_prompt))

        print("Audit request resolved:",
            audit_assessment.request_resolved,)

        print("Audit request reason:",
            audit_assessment.reason,)

        if audit_assessment.request_resolved:
            resolved_requests = list(
                state.get("resolved_audit_requests", [],))

            if (active_audit_request not in resolved_requests):
                resolved_requests.append(active_audit_request)

            resolved_audit_evidence = list(
                state.get("resolved_audit_evidence", [],))

            resolution_record = (
                f"Request: {active_audit_request}\n"
                f"Resolution: "
                f"{audit_assessment.reason}"
            )

            if (resolution_record not in resolved_audit_evidence):
                resolved_audit_evidence.append(resolution_record)

            remaining_requests = [
                request.strip()
                for request in state.get("fix_plan_investigation_requests", [],)
                if request.strip()
                and request.strip()
                not in resolved_requests
            ]

            next_active_request = (remaining_requests[0] if remaining_requests else "")

            updates.update(
                {
                    "resolved_audit_requests": (resolved_requests),
                    "resolved_audit_evidence": (resolved_audit_evidence),
                    "active_audit_request": (next_active_request),
                    "audit_investigation_active": (bool(next_active_request)),
                }
            )

            if not next_active_request:
                updates["status"] = (
                    "audit_investigation_resolved"
                )

    return updates





def reopen_investigation(state: IssueAgentState):
    print("\n[reopen_investigation]")
    print("Human requested additional investigation.")

    additional_rounds = 2

    active_audit_request = state.get(
        "active_audit_request",
        "",
    ).strip()

    review_feedback = state.get(
        "review_feedback",
        "",
    ).strip()

    # Preserve an already-active audit request.
    # Otherwise, explicit human investigate_more feedback becomes
    # the focused investigation request.
    if active_audit_request:
        focused_request = active_audit_request

        print(
            "Reopening unresolved audit request:",
            focused_request,
        )

    elif review_feedback:
        focused_request = review_feedback

        print(
            "Opening human-requested investigation:",
            focused_request,
        )

    else:
        focused_request = ""

        print(
            "No specific investigation request supplied; "
            "reopening generic investigation."
        )

    audit_investigation_active = bool(focused_request)

    return {
        "investigation_complete": False,
        "max_investigation_rounds": max(
            state["max_investigation_rounds"],
            state["investigation_round"] + additional_rounds,
        ),
        "max_evidence_rounds": max(
            state["max_evidence_rounds"],
            state["evidence_round"] + additional_rounds,
        ),
        "active_audit_request": focused_request,
        "audit_investigation_active": (
            audit_investigation_active
        ),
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




def finish_audit_investigation(state: IssueAgentState,):
    print("\n[finish_audit_investigation]")
    print("All fix-plan audit requests were resolved.")

    return {
        "investigation_complete": True,
        "audit_investigation_active": False,
        "stop_reason": "audit_requests_resolved",
        "status": "audit_investigation_complete",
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

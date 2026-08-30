from issue_agent.state import IssueAgentState
from issue_agent.llm import model
from issue_agent.models import (FixStrategyEvaluation, FixPlan, FixPlanAudit,)



fix_planner_model = model.with_structured_output(
    FixPlan,
    method="json_schema",
    strict=True,
)

audit_model = model.with_structured_output(
    FixPlanAudit,
    method="json_schema",
    strict=True,
)



def evaluate_fix_strategies(state: IssueAgentState):
    print("\n[evaluate_fix_strategies]")

    strategy_model = model.bind(max_completion_tokens=3072,).with_structured_output(FixStrategyEvaluation)

    prompt = f"""
You are evaluating possible fix strategies for a software regression.

Do NOT write the final implementation plan yet.

Produce the smallest useful strategy comparison grounded only in the
inspected evidence and constraint analysis.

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

1. Return 2 to 4 genuinely distinct candidate strategies.
2. candidate_strategies must never be empty.
3. selected_strategy must never be empty.
4. selection_reason must never be empty.
5. Reject strategies that violate confirmed invariants or preservation
   requirements.
6. Penalize strategies that depend heavily on unresolved assumptions.
7. Prefer the narrowest strategy that resolves the root cause while
   preserving compatibility.
8. Do not treat inferred constraints as confirmed facts.
9. Do not invent implementation details not supported by inspected evidence.
10. Keep every item concise and avoid repeating the same strategy in
    different wording.
11. unresolved_strategy_risks should contain only MATERIAL remaining risks.
12. If evidence is insufficient to safely implement any candidate, still
    compare the plausible strategies, select the least speculative strategy,
    explicitly explain the evidence limitation, and set confidence to low.
"""

    evaluation = strategy_model.invoke(prompt)

    print(
        f"Candidate strategies: "
        f"{evaluation.candidate_strategies}"
    )
    print(
        f"Rejected strategies: "
        f"{evaluation.rejected_strategies}"
    )
    print(
        f"Selected strategy: "
        f"{evaluation.selected_strategy}"
    )
    print(
        f"Selection reason: "
        f"{evaluation.selection_reason}"
    )
    print(
        f"Unresolved strategy risks: "
        f"{evaluation.unresolved_strategy_risks}"
    )
    print(
        f"Strategy confidence: "
        f"{evaluation.confidence}"
    )

    return {
        "candidate_fix_strategies": (evaluation.candidate_strategies),
        "rejected_fix_strategies": (evaluation.rejected_strategies),
        "selected_fix_strategy": (evaluation.selected_strategy),
        "fix_strategy_selection_reason": (evaluation.selection_reason),
        "unresolved_fix_strategy_risks": (evaluation.unresolved_strategy_risks),
        "fix_strategy_confidence": (evaluation.confidence),
        "status": "fix_strategy_evaluated",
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

- Do not treat the root-cause hypothesis as proven when evidence is
  insufficient.

- Preserve confirmed invariants, compatibility requirements, and
  preservation requirements.

- Treat inferred constraints and risky assumptions as uncertain.

- Base the plan on the selected strategy.

- Do not reintroduce rejected strategies without new inspected evidence.

- recommended_changes may contain only behavior justified by inspected
  evidence.

- Put assumption-dependent implementation details in
  assumption_dependent_changes.

- files_to_modify must contain only files that inspected evidence shows
  actually require code changes for the selected fix strategy.

- Do not place a file in files_to_modify merely because it was inspected,
  is related to the issue, appears in the call path, defines the public API,
  or contains configuration/data related to the affected behavior.

- If a file is relevant but inspected evidence does not establish that code
  in that file must change, place it in candidate_files_to_modify instead.

- Use candidate_files_to_modify for plausible but unconfirmed modification
  locations.

- Do not invent repository files or implementation details.

- Every file in files_to_modify must have at least one recommended_change
  that clearly describes the required modification in that file.

- Do not assign a recommended_change for one file to a different file.

- Test files do not need to be included in files_to_modify merely because
  tests should be added or updated. Record test work in
  tests_to_add_or_update unless inspected evidence establishes an exact test
  file that must be modified.

- Keep unresolved evidence gaps in open_questions.

- Keep confidence conservative when important evidence is missing.

Keep the structured output concise:
- summary: at most 2 sentences
- at most 5 items per list field
- each list item: at most 2 sentences
- include only information needed for implementation or review
"""

    plan = fix_planner_model.invoke(prompt)

    repository_files = set(state["repo_files"])

    confirmed_files = list(
        dict.fromkeys(
            path.strip()
            for path in plan.files_to_modify
            if (
                path.strip()
                and path.strip() in repository_files
            )
        )
    )

    candidate_files = list(
        dict.fromkeys(
            path.strip()
            for path in plan.candidate_files_to_modify
            if (
                path.strip()
                and path.strip() in repository_files
            )
        )
    )

    # Do not keep the same path as both confirmed and candidate.
    candidate_files = [
        path
        for path in candidate_files
        if path not in confirmed_files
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

            elif path not in candidate_files:
                candidate_files.append(path)

        confirmed_files = still_confirmed

    print(
        "Fix summary:",
        plan.summary,
    )

    print(
        "Confirmed files to modify:",
        confirmed_files,
    )

    print(
        "Candidate files to modify:",
        candidate_files,
    )

    print(
        "Recommended changes:",
        plan.recommended_changes,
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

1. A definite modification file must be supported by inspected repository evidence.

2. Flag implementation details that prescribe behavior in uninspected code.

3. Flag changes that broaden the fix beyond the selected strategy or issue.

4. Flag any conflict with confirmed invariants, compatibility requirements,
   or preservation requirements.

5. Preserve unresolved strategy risks and evidence gaps that could materially
   change the proposed fix.

6. Distinguish MATERIAL missing evidence from CORROBORATIVE missing evidence.

   Material missing evidence:
   - could change the identified failure mechanism,
   - could change which file or code path must be modified,
   - could invalidate the selected strategy,
   - could reveal a compatibility or preservation constraint that changes
     the implementation.

   Corroborative missing evidence:
   - runtime traces that only confirm an already-inspected call chain,
   - tests that only reproduce behavior already directly explained by
     inspected implementation,
   - changelog or historical confirmation when the current historical source
     already establishes the defect,
   - additional examples that do not affect the proposed implementation.

7. Do NOT require additional investigation solely for corroborative evidence.

8. Direct inspected source evidence may be sufficient without a runtime trace
   when it establishes a complete causal chain:

   observed symptom
   → inspected execution path
   → concrete implementation defect
   → narrowly supported modification

   and no contradictory evidence or material unresolved constraint exists.

9. Tests are important for validating a patch, but the absence of an existing
   test is not by itself evidence that an otherwise grounded fix plan is unsafe.

10. Check whether implementation confidence matches the evidence.

11. Approve when the draft is grounded, narrowly scoped, constraint-safe,
    and no MATERIAL evidence gap could reasonably change the proposed fix.

12. Set needs_more_investigation=True only when the missing evidence is
    material to root cause, modification target, strategy, compatibility,
    preservation, or implementation safety.
"""

    audit = audit_model.invoke(prompt)

    print("\nUnsupported modification files:", audit.unsupported_modification_files,)
    print("\nUnsupported implementation details:", audit.unsupported_implementation_details,)
    print("\nScope expansion issues:", audit.scope_expansion_issues,)
    print("\nViolated constraints:", audit.violated_constraints,)
    print("\nMissing risks/questions:", audit.missing_risks_or_questions,)
    print("\nConfidence mismatch:", audit.confidence_mismatch,)
    print("\nApproved:", audit.approved,)
    print("\nRevision instructions:", audit.revision_instructions,)
    print("\nNeeds more investigation:", audit.needs_more_investigation,)
    print("\nInvestigation requests:", audit.investigation_requests,)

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




def finish_fix_plan_blocked(state: IssueAgentState,):
    print("\n[finish_fix_plan_blocked]")

    resolved_requests = {request.strip()
        for request in state.get("resolved_audit_requests", [],)
        if request.strip()
    }

    unresolved_requests = [request.strip()
        for request in state.get("fix_plan_investigation_requests", [],)
        if request.strip()
        and request.strip() not in resolved_requests
    ]

    if unresolved_requests:
        block_reason = (
            "A safe fix plan cannot be completed from the currently "
            "available repository evidence. Required evidence remains "
            "unresolved after the allowed fix-plan investigations:\n- "
            + "\n- ".join(unresolved_requests)
        )
    else:
        block_reason = (
            "A safe fix plan cannot be completed because the fix-plan "
            "audit still requires additional repository evidence after "
            "the allowed investigation budget was exhausted."
        )

    print("Fix planning blocked by unresolved evidence.")

    if unresolved_requests:
        print("Unresolved evidence requests:")

        for request in unresolved_requests:
            print("-", request)

    return {
        "fix_plan_blocked": True,
        "fix_plan_block_reason": block_reason,
        "audit_investigation_active": False,
        "active_audit_request": "",
        "fix_plan_approved": False,
        "status": "fix_plan_blocked",
    }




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

    resolved_requests = {request.strip() for request in state.get("resolved_audit_requests", []) if request.strip()}

    unresolved_requests = [request.strip() for request in state["fix_plan_investigation_requests"]
        if request.strip()
        and request.strip() not in resolved_requests
    ]

    active_request = (unresolved_requests[0] if unresolved_requests else "")

    print(
        f"Preparing audit investigation "
        f"{next_round}/{state['max_fix_plan_investigations']}"
    )

    if active_request:
        print("Active audit request:", active_request)

    return {
        "fix_plan_investigation_round": next_round,
        "max_investigation_rounds": max(state["max_investigation_rounds"], state["investigation_round"] + 2,),
        "max_evidence_rounds": max(state["max_evidence_rounds"], state["evidence_round"] + 2,),
        "review_feedback": (
            "Fix-plan audit requested additional evidence.\n"
            "Current active request:\n"
            f"{active_request}"
        ),
        "active_audit_request": active_request,
        "audit_investigation_active": True,
        "status": "fix_plan_investigation_requested",
    }

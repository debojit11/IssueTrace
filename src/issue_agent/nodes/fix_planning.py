from issue_agent.state import IssueAgentState
from issue_agent.llm import model, groq_gpt_oss_model
from issue_agent.models import (FixStrategyEvaluation, FixPlan, FixPlanAudit,)



fix_planner_model = model.with_structured_output(
    FixPlan,
    method="json_schema",
    strict=True,
)

audit_model = groq_gpt_oss_model.with_structured_output(
    FixPlanAudit,
    method="json_schema",
    strict=True,
)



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

    audit = audit_model.invoke(prompt)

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
        "max_investigation_rounds": max(state["max_investigation_rounds"], state["investigation_round"] + 2,),
        "max_evidence_rounds": max(state["max_evidence_rounds"], state["evidence_round"] + 2,),
        "review_feedback": ("Fix-plan audit requested additional evidence:\n" + "\n".join(state["fix_plan_investigation_requests"])),
        "audit_investigation_active": True,
        "status": "fix_plan_investigation_requested",
    }
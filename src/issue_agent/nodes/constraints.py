from issue_agent.state import IssueAgentState
from issue_agent.llm import model
from issue_agent.models import ConstraintAnalysis






def analyze_constraints(state: IssueAgentState):
    print("\n[analyze_constraints]")

    constraint_model = model.bind(max_completion_tokens=3072)

    structured_model = constraint_model.with_structured_output(ConstraintAnalysis)

    resolved_audit_requests = "\n".join(
        f"- {request}"
        for request in state.get(
            "resolved_audit_requests",
            [],
        )
    ) or "None."

    resolved_audit_evidence = "\n\n".join(
      state.get(
         "resolved_audit_evidence",
         [],
      )
   ) or "None."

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

9. Resolved audit evidence questions were already answered by directly
   inspected repository evidence during fix-plan audit investigation.

10. Do not reintroduce a resolved audit question as:
    - a risky assumption,
    - additional evidence needed,
    - an inferred unresolved constraint,
    unless newly inspected evidence contradicts or materially weakens
    the earlier resolution.

11. A resolved audit question does not automatically make every related
    claim a confirmed invariant. Preserve the distinction between:
    - what the inspected evidence directly established, and
    - broader conclusions that remain inferred.

12. Do not ask to inspect evidence that the audit workflow has already
    explicitly marked resolved.

Resolved audit evidence contains repository-grounded answers to
previous material audit questions.

Do not reintroduce a question as a risky assumption or additional
evidence requirement when its resolution below directly answers it,
unless newer inspected evidence contradicts that resolution.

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

Resolved audit evidence questions:
{resolved_audit_requests}

Resolved audit evidence:
{resolved_audit_evidence}
"""

    analysis = structured_model.invoke(prompt)

    print(f"Confirmed invariants: {analysis.confirmed_invariants}")
    print(f"Inferred constraints: {analysis.inferred_constraints}")
    print(
        f"Compatibility requirements: "
        f"{analysis.compatibility_requirements}"
    )
    print(
        f"Preservation requirements: "
        f"{analysis.preservation_requirements}"
    )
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

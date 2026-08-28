from issue_agent.state import IssueAgentState
from issue_agent.llm import model
from issue_agent.models import ConstraintAnalysis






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
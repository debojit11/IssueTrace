from issue_agent.state import IssueAgentState
from issue_agent.llm import model
from issue_agent.models import PatchEvaluation




def evaluate_patch_and_tests(state: IssueAgentState):
    print("\n[evaluate_patch_and_tests]")

    structured_model = model.with_structured_output(PatchEvaluation)

    prompt = f"""
You are evaluating a proposed repository patch using the available
fix-plan constraints and controlled test evidence.

Your job is NOT to approve the patch automatically.

Patch target:
{state["patch_target_file"]}

Patch change summary:
{state["patch_change_summary"]}

Generated patch:
{state["generated_patch"]}

Fix summary:
{state["fix_summary"]}

Confirmed invariants:
{state["confirmed_invariants"]}

Compatibility requirements:
{state["compatibility_requirements"]}

Preservation requirements:
{state["preservation_requirements"]}

Known patch risks:
{state["patch_risks"]}

Selected test targets:
{state["test_targets"]}

Test-selection reason:
{state["test_reason"]}

Test execution status:
{state["test_execution_status"]}

Test command:
{state["test_command"]}

Test exit code:
{state["test_exit_code"]}

Test passed:
{state["test_passed"]}

Test timed out:
{state["test_timed_out"]}

Test stdout:
{state["test_stdout"]}

Test stderr:
{state["test_stderr"]}

Test total count:
{state["test_total_count"]}

Test pass count:
{state["test_pass_count"]}

Test fail count:
{state["test_fail_count"]}

Test error count:
{state["test_error_count"]}

Rules:

1. A passing test does not prove the whole patch is production-safe.

2. If test execution was skipped, do not claim any runtime behavior was validated.

3. If tests failed, distinguish a likely behavioral regression from
   environment/dependency/infrastructure failure when the evidence supports it.

4. If execution timed out, treat runtime validation as incomplete.

5. behavior_validated must include only behavior directly supported by
   the available execution evidence.

6. unvalidated_behavior should identify important patch-related behavior
   that the selected tests did not establish.

7. regression_risks must consider confirmed invariants, compatibility
   requirements, preservation requirements, and patch scope.

8. additional_validation_needed should be concrete and evidence-driven.

9. ready_for_human_patch_review means the evidence is sufficient for a
   human to review the patch/test package. It does NOT mean the patch is
   automatically approved or safe to merge.

10. Keep confidence calibrated. Missing, skipped, failed, or narrow test
    evidence should reduce confidence rather than being hand-waved away.

11. Treat the deterministic test counts as authoritative facts.

12. Do not summarize a mixed result as "all tests failed" when
    test_pass_count is greater than zero.

13. If some tests passed and others failed for an infrastructure reason,
    explicitly preserve both facts:
    - what passed,
    - what failed,
    - why the failed tests did not complete successfully.

14. Do not claim that passing tests validated behavior unless those tests
    actually exercise that behavior according to the available evidence.
"""

    evaluation = structured_model.invoke(prompt)

    ready_for_human_patch_review = (evaluation.ready_for_human_patch_review)

    if not state.get("patch_validation_approved", False):
        ready_for_human_patch_review = False

    print("Patch validation confidence:", evaluation.patch_validation_confidence,)
    print("Ready for human patch review:", ready_for_human_patch_review,)

    return {
        "test_evidence_summary": (evaluation.test_evidence_summary),
        "behavior_validated": (evaluation.behavior_validated),
        "unvalidated_behavior": (evaluation.unvalidated_behavior),
        "regression_risks": (evaluation.regression_risks),
        "environment_or_infrastructure_issues": (evaluation.environment_or_infrastructure_issues),
        "additional_validation_needed": (evaluation.additional_validation_needed),
        "patch_validation_confidence": (evaluation.patch_validation_confidence),
        "ready_for_human_patch_review": ready_for_human_patch_review,
        "status": "patch_evaluated",}
from issue_agent.state import IssueAgentState
from issue_agent.llm import model
from issue_agent.models import PatchEvaluation




def evaluate_patch_and_tests(state: IssueAgentState):
    print("\n[evaluate_patch_and_tests]")

    evaluation_model = model.bind(max_completion_tokens=3072,).with_structured_output(PatchEvaluation)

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

Deterministic patch validation approved:
{state.get("patch_validation_approved", False)}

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

2. If test execution was skipped, do not claim any runtime behavior was
   validated.

3. If tests failed, distinguish a likely behavioral regression from an
   environment, dependency, runner, or infrastructure failure when the
   evidence supports that distinction.

4. A status beginning with "skipped_" means controlled runtime validation
   did not complete. It does NOT by itself mean the patch is behaviorally
   incorrect.

5. In particular, "skipped_dependencies_unavailable" and
   "skipped_runner_unavailable" are environment limitations, not behavioral
   test failures.

6. If execution timed out, treat runtime validation as incomplete.

7. behavior_validated must include only behavior directly supported by
   completed execution evidence.

8. unvalidated_behavior should identify important patch-related behavior
   that the selected tests did not establish.

9. regression_risks must consider confirmed invariants, compatibility
   requirements, preservation requirements, and patch scope.

10. additional_validation_needed should be concrete and evidence-driven.

11. ready_for_human_patch_review means the patch and available evidence form
    a useful package for a human reviewer to inspect. It does NOT mean the
    patch is automatically approved, behaviorally validated, or safe to
    merge.

12. Missing repository dependencies or an unavailable repository test runner
    should be recorded as an environment/infrastructure limitation. Such a
    limitation may reduce confidence and leave behavior unvalidated, but it
    does not by itself make a structurally approved patch unsuitable for
    human review.

13. Keep confidence calibrated. Missing, skipped, failed, or narrow test
    evidence should reduce confidence rather than being hand-waved away.

14. Treat the deterministic test counts as authoritative facts.

15. Do not summarize a mixed result as "all tests failed" when
    test_pass_count is greater than zero.

16. If some tests passed and others failed for an infrastructure reason,
    explicitly preserve both facts:
    - what passed,
    - what failed,
    - why the failed tests did not complete successfully.

17. Do not claim that passing tests validated behavior unless those tests
    actually exercise that behavior according to the available evidence.
"""

    evaluation = evaluation_model.invoke(prompt)

    behavior_validated = list(evaluation.behavior_validated)

    execution_status = state["test_execution_status"]

    # A skipped execution provides no runtime behavioral validation.
    if execution_status.startswith("skipped_"):
        behavior_validated = []

    ready_for_human_patch_review = (evaluation.ready_for_human_patch_review)

    patch_validation_approved = state.get("patch_validation_approved",False)

    # A structurally invalid/unapproved patch must never advance.
    if not patch_validation_approved:
        ready_for_human_patch_review = False

    # These statuses mean test execution was attempted but could not
    # complete because the repository's runtime environment was not
    # available. They are not behavioral failures.
    #
    # If deterministic patch validation succeeded, the patch/evidence
    # package is still appropriate for human review, with runtime
    # behavior explicitly left unvalidated.
    elif execution_status in {
        "skipped_dependencies_unavailable",
        "skipped_runner_unavailable",
    }:
        ready_for_human_patch_review = True

    print(
        "Test execution status:",
        execution_status,
    )

    print(
        "Patch validation confidence:",
        evaluation.patch_validation_confidence,
    )

    print(
        "Ready for human patch review:",
        ready_for_human_patch_review,
    )

    return {
        "test_evidence_summary": (evaluation.test_evidence_summary),
        "behavior_validated": (behavior_validated),
        "unvalidated_behavior": (evaluation.unvalidated_behavior),
        "regression_risks": (evaluation.regression_risks),
        "environment_or_infrastructure_issues": (evaluation.environment_or_infrastructure_issues),
        "additional_validation_needed": (evaluation.additional_validation_needed),
        "patch_validation_confidence": (evaluation.patch_validation_confidence),
        "ready_for_human_patch_review": (ready_for_human_patch_review),
        "status": "patch_evaluated",
    }
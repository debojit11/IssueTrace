from issue_agent.state import IssueAgentState
from issue_agent.llm import model
from issue_agent.models import TestExecutionPlan
from issue_agent.github_client import (get_repository_snapshot, materialize_repository_workspace,)
from issue_agent.test_runner import (apply_patch_to_workspace, run_pytest_targets,)
from issue_agent.nodes.patching import validate_patch_structure




def plan_tests(state: IssueAgentState):
    print("\n[plan_tests]")

    structured_model = model.with_structured_output(TestExecutionPlan)

    snapshot = get_repository_snapshot(state["repo_url"], state["repo_ref"],)

    test_candidate_contents = {}

    for path in state["repo_files"]:
        path_lower = path.lower()

        is_python_test = (
            path_lower.endswith(".py")
            and (
                path_lower.startswith("test")
                or "/test" in path_lower
                or "tests/" in path_lower
            )
        )

        if not is_python_test:
            continue

        content = snapshot.get(path)

        if content is not None:
            test_candidate_contents[path] = content[:6000]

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

Candidate test source evidence:
{test_candidate_contents}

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

8. A test target may be selected only when its supplied source evidence
   demonstrates that it exercises behavior relevant to this patch.

9. Do not infer what a test covers from its filename or directory path alone.

10. If the supplied test source does not show that it exercises the changed
    behavior, do not select it.

11. Do not claim that a test uses typer.Option, typer.Argument, or any other
    API unless that usage is visible in the supplied test source.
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
            "test_total_count": 0,
            "test_pass_count": 0,
            "test_fail_count": 0,
            "test_error_count": 0,
            "test_execution_status": "skipped_no_test_targets",
            "status": "test_execution_skipped",
        }

    return {
        "test_execution_status": "ready",
        "status": "tests_ready_for_execution",
    }





def prepare_test_workspace(state: IssueAgentState):
    print("\n[prepare_test_workspace]")

    if not state["patch_validation_approved"]:
        print("Patch is not validated. Workspace preparation skipped.")

        return {
            "test_workspace_path": "",
            "test_workspace_status": "skipped_patch_not_validated",
            "test_patch_applied": False,
            "test_command": [],
            "test_exit_code": -1,
            "test_stdout": "",
            "test_stderr": "",
            "test_passed": False,
            "test_timed_out": False,
            "test_total_count": 0,
            "test_pass_count": 0,
            "test_fail_count": 0,
            "test_error_count": 0,
            "test_execution_status": "skipped_patch_not_validated",
            "status": "test_workspace_skipped",
        }

    structure_issues = validate_patch_structure(
        state["generated_patch"],
        state["patch_target_file"],
    )

    if structure_issues:
        print("Patch failed structural re-validation.")

        return {
            "test_workspace_path": "",
            "test_workspace_status": "skipped_invalid_patch_structure",
            "test_patch_applied": False,
            "test_command": [],
            "test_exit_code": -1,
            "test_stdout": "",
            "test_stderr": "",
            "test_passed": False,
            "test_timed_out": False,
            "test_total_count": 0,
            "test_pass_count": 0,
            "test_fail_count": 0,
            "test_error_count": 0,
            "test_execution_status": "skipped_invalid_patch_structure",
            "status": "test_workspace_skipped",
        }

    try:
        workspace_path = materialize_repository_workspace(
            state["repo_url"],
            state["repo_ref"],
        )
    except Exception as exc:
        error_message = (
            f"{type(exc).__name__}: {exc}"
        )

        print(
            "Workspace materialization failed:",
            error_message,
        )

        return {
            "test_workspace_path": "",
            "test_workspace_status": "workspace_materialization_failed",
            "test_patch_applied": False,
            "test_command": [],
            "test_exit_code": -1,
            "test_stdout": "",
            "test_stderr": error_message,
            "test_passed": False,
            "test_timed_out": False,
            "test_total_count": 0,
            "test_pass_count": 0,
            "test_fail_count": 0,
            "test_error_count": 0,
            "test_execution_status": "workspace_materialization_failed",
            "status": "test_workspace_failed",
        }

    try:
        apply_patch_to_workspace(
            workspace_path,
            state["generated_patch"],
        )
    except Exception as exc:
        error_message = (
            f"{type(exc).__name__}: {exc}"
        )

        print(
            "Patch application failed:",
            error_message,
        )

        return {
            "test_workspace_path": workspace_path,
            "test_workspace_status": "patch_apply_failed",
            "test_patch_applied": False,
            "test_command": [],
            "test_exit_code": -1,
            "test_stdout": "",
            "test_stderr": error_message,
            "test_passed": False,
            "test_timed_out": False,
            "test_total_count": 0,
            "test_pass_count": 0,
            "test_fail_count": 0,
            "test_error_count": 0,
            "test_execution_status": "patch_apply_failed",
            "status": "test_workspace_failed",
        }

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
            "test_total_count": 0,
            "test_pass_count": 0,
            "test_fail_count": 0,
            "test_error_count": 0,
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
            "test_total_count": 0,
            "test_pass_count": 0,
            "test_fail_count": 0,
            "test_error_count": 0,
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
            "test_total_count": 0,
            "test_pass_count": 0,
            "test_fail_count": 0,
            "test_error_count": 0,
            "test_execution_status": "skipped_workspace_not_ready",
            "status": "test_execution_skipped",
        }

    try:
        result = run_pytest_targets(workspace_path=state["test_workspace_path"], test_targets=state["test_targets"], timeout_seconds=120,)
    except Exception as exc:
        error_message = f"{type(exc).__name__}: {exc}"

        print("Controlled test runner failed:", error_message)

        return {
            "test_command": [],
            "test_exit_code": -1,
            "test_stdout": "",
            "test_stderr": error_message,
            "test_passed": False,
            "test_timed_out": False,
            "test_total_count": 0,
            "test_pass_count": 0,
            "test_fail_count": 0,
            "test_error_count": 0,
            "test_execution_status": "runner_error",
            "status": "test_execution_failed",
        }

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
        "test_total_count": result["total_count"],
        "test_pass_count": result["pass_count"],
        "test_fail_count": result["fail_count"],
        "test_error_count": result["error_count"],
        "test_execution_status": execution_status,
        "status": "tests_executed",
    }
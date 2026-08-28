import subprocess
from pathlib import Path
import os
import sys
import re


def apply_patch_to_workspace(workspace_path: str, patch: str,) -> None:
    """
    Validate and apply a unified diff inside an isolated test workspace.

    The command is fixed by IssueTrace. No model-generated shell command
    is executed.
    """

    workspace = Path(workspace_path)

    if not workspace.is_dir():
        raise RuntimeError(f"Test workspace does not exist: {workspace_path}")

    if not patch.strip():
        raise RuntimeError("Cannot apply an empty patch.")

    check_result = subprocess.run(
        ["git", "apply", "--no-index", "--check", "-"],
        cwd=workspace,
        input=patch.encode("utf-8"),
        capture_output=True,
        timeout=30,
        shell=False,
    )

    if check_result.returncode != 0:
        raise RuntimeError(
            "Patch failed git apply --check:\n" + check_result.stderr.decode("utf-8", errors="replace",))

    apply_result = subprocess.run(
        ["git", "apply", "--no-index", "-"],
        cwd=workspace,
        input=patch.encode("utf-8"),
        capture_output=True,
        timeout=30,
        shell=False,
    )

    if apply_result.returncode != 0:
        raise RuntimeError("Patch failed to apply:\n" + apply_result.stderr.decode("utf-8", errors="replace",))




def build_pytest_command(workspace_path: str, test_targets: list[str],) -> list[str]:
    """
    Build a controlled pytest command from repository test targets.

    The executable and pytest invocation are fixed by IssueTrace.
    Test targets may identify a file or pytest node inside that file.
    """

    workspace = Path(workspace_path).resolve()

    if not workspace.is_dir():
        raise RuntimeError(f"Test workspace does not exist: {workspace_path}")

    if not test_targets:
        raise ValueError("Cannot build pytest command without test targets.")

    validated_targets: list[str] = []

    for target in test_targets:
        if not target or target != target.strip():
            raise ValueError(f"Invalid pytest target: {target!r}")

        if any(
            token in target
            for token in (
                " ",
                "\t",
                "\n",
                "\r",
                "|",
                "&",
                ";",
                ">",
                "<",
            )
        ):
            raise ValueError(f"Unsafe pytest target: {target!r}")

        file_part = target.split("::", 1)[0]

        if not file_part.endswith(".py"):
            raise ValueError(
                "Pytest target must reference a Python test file: "
                f"{target!r}"
            )

        relative_path = Path(file_part)

        if relative_path.is_absolute():
            raise ValueError(f"Absolute test paths are not allowed: {target!r}")

        resolved_file = (workspace / relative_path).resolve()

        try:
            resolved_file.relative_to(workspace)
        except ValueError as exc:
            raise ValueError(f"Test target escapes workspace: {target!r}") from exc

        if not resolved_file.is_file():
            raise ValueError(f"Test target does not exist: {target!r}")

        validated_targets.append(target)

    return [
        sys.executable,
        "-m",
        "pytest",
        *validated_targets,
    ]





def run_pytest_targets(workspace_path: str, test_targets: list[str], timeout_seconds: int = 120,) -> dict:
    """
    Execute allowlisted pytest targets inside the isolated workspace.
    """

    command = build_pytest_command(workspace_path, test_targets,)

    try:
        result = subprocess.run(
            command,
            cwd=workspace_path,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            shell=False,
            env=os.environ.copy(),
        )

        counts = parse_pytest_counts(result.stdout)

        return {
            "command": command,
            "exit_code": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "passed": result.returncode == 0,
            "timed_out": False,
            "total_count": counts["total"],
            "pass_count": counts["passed"],
            "fail_count": counts["failed"],
            "error_count": counts["errors"],
        }

    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""

        if isinstance(stdout, bytes):
            stdout = stdout.decode("utf-8", errors="replace",)

        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", errors="replace",)

        counts = parse_pytest_counts(stdout)

        return {
            "command": command,
            "exit_code": -1,
            "stdout": stdout,
            "stderr": stderr,
            "passed": False,
            "timed_out": True,
            "total_count": counts["total"],
            "pass_count": counts["passed"],
            "fail_count": counts["failed"],
            "error_count": counts["errors"],
        }



def parse_pytest_counts(stdout: str) -> dict[str, int]:
    """
    Extract pytest result counts from the final summary line.

    Returns zero for counts that are not present.
    """

    counts = {
        "total": 0,
        "passed": 0,
        "failed": 0,
        "errors": 0,
    }

    if not stdout:
        return counts

    passed_match = re.search(r"(\d+)\s+passed", stdout)
    failed_match = re.search(r"(\d+)\s+failed", stdout)
    error_match = re.search(r"(\d+)\s+errors?", stdout)

    if passed_match:
        counts["passed"] = int(passed_match.group(1))

    if failed_match:
        counts["failed"] = int(failed_match.group(1))

    if error_match:
        counts["errors"] = int(error_match.group(1))

    counts["total"] = (
        counts["passed"] + counts["failed"] + counts["errors"])

    return counts
import subprocess
from pathlib import Path
import os
import sys
import re
import json
import shutil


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






def detect_test_environment(workspace_path: str) -> dict:
    workspace = Path(workspace_path).resolve()

    if not workspace.is_dir():
        raise RuntimeError(
            f"Test workspace does not exist: {workspace_path}"
        )

    environment = {
        "language_family": "unknown",
        "test_runner": "",
        "package_manager": "",
    }

    pyproject_path = workspace / "pyproject.toml"

    if pyproject_path.is_file():
        pyproject_text = pyproject_path.read_text(
            encoding="utf-8",
            errors="replace",
        )

        if "[tool.pytest" in pyproject_text or "pytest" in pyproject_text:
            environment.update({
                "language_family": "python",
                "test_runner": "pytest",
            })

            return environment

    package_json_path = workspace / "package.json"

    if not package_json_path.is_file():
        return environment

    package_data = json.loads(package_json_path.read_text(encoding="utf-8"))

    environment["language_family"] = "javascript"

    package_manager = package_data.get("packageManager", "")

    if package_manager:
        environment["package_manager"] = package_manager.split("@", 1)[0]
    elif (workspace / "bun.lock").is_file() or (
        workspace / "bun.lockb"
    ).is_file() or (workspace / "bunfig.toml").is_file():
        environment["package_manager"] = "bun"
    elif (workspace / "pnpm-lock.yaml").is_file():
        environment["package_manager"] = "pnpm"
    elif (workspace / "yarn.lock").is_file():
        environment["package_manager"] = "yarn"
    elif (workspace / "package-lock.json").is_file():
        environment["package_manager"] = "npm"

    test_script = (
        package_data.get("scripts", {})
        .get("test", "")
        .strip()
    )

    first_token = test_script.split(maxsplit=1)[0] if test_script else ""

    if first_token == "vitest":
        environment["test_runner"] = "vitest"
    elif test_script == "bun test" or test_script.startswith("bun test "):
        environment["test_runner"] = "bun_test"
    elif first_token == "jest":
        environment["test_runner"] = "jest"

    return environment



def run_vitest_targets(
    workspace_path: str,
    test_targets: list[str],
    timeout_seconds: int = 120,
) -> dict:
    """
    Execute allowlisted Vitest targets using the repository's pnpm test
    script inside the isolated workspace.
    """

    workspace = Path(workspace_path).resolve()

    if not workspace.is_dir():
        raise RuntimeError(
            f"Test workspace does not exist: {workspace_path}"
        )

    if not test_targets:
        raise ValueError(
            "Cannot build Vitest command without test targets."
        )

    allowed_extensions = (
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".mjs",
        ".cjs",
    )

    validated_targets: list[str] = []

    for target in test_targets:
        if not target or target != target.strip():
            raise ValueError(f"Invalid Vitest target: {target!r}")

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
            raise ValueError(f"Unsafe Vitest target: {target!r}")

        if not target.endswith(allowed_extensions):
            raise ValueError(
                "Vitest target must reference a JS/TS test file: "
                f"{target!r}"
            )

        relative_path = Path(target)

        if relative_path.is_absolute():
            raise ValueError(
                f"Absolute test paths are not allowed: {target!r}"
            )

        resolved_file = (workspace / relative_path).resolve()

        try:
            resolved_file.relative_to(workspace)
        except ValueError as exc:
            raise ValueError(
                f"Test target escapes workspace: {target!r}"
            ) from exc

        if not resolved_file.is_file():
            raise ValueError(
                f"Test target does not exist: {target!r}"
            )

        validated_targets.append(target)

    package_manager_command = resolve_package_manager_command("pnpm")

    if package_manager_command is None:
        raise FileNotFoundError("pnpm is not available directly or through Corepack.")

    command = [
        *package_manager_command,
        "test",
        "--",
        *validated_targets,
    ]
    try:
        result = subprocess.run(
            command,
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            shell=False,
            env=os.environ.copy(),
        )

        return {
            "command": command,
            "exit_code": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "passed": result.returncode == 0,
            "timed_out": False,
            "total_count": 0,
            "pass_count": 0,
            "fail_count": 0,
            "error_count": 0,
        }

    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""

        if isinstance(stdout, bytes):
            stdout = stdout.decode(
                "utf-8",
                errors="replace",
            )

        if isinstance(stderr, bytes):
            stderr = stderr.decode(
                "utf-8",
                errors="replace",
            )

        return {
            "command": command,
            "exit_code": -1,
            "stdout": stdout,
            "stderr": stderr,
            "passed": False,
            "timed_out": True,
            "total_count": 0,
            "pass_count": 0,
            "fail_count": 0,
            "error_count": 0,
        }


def run_test_targets(workspace_path: str, test_targets: list[str], timeout_seconds: int = 120,) -> dict:
    """
    Dispatch controlled test execution based on repository metadata.
    """

    environment = detect_test_environment(workspace_path)

    if environment["test_runner"] == "pytest":
        return run_pytest_targets(
            workspace_path=workspace_path,
            test_targets=test_targets,
            timeout_seconds=timeout_seconds,
        )

    if (
        environment["test_runner"] == "vitest"
        and environment["package_manager"] == "pnpm"
    ):
        return run_vitest_targets(
            workspace_path=workspace_path,
            test_targets=test_targets,
            timeout_seconds=timeout_seconds,
        )


    if (environment["test_runner"] == "bun_test"
        and environment["package_manager"] == "bun"):
        return run_bun_test_targets(
            workspace_path=workspace_path,
            test_targets=test_targets,
            timeout_seconds=timeout_seconds,
        )

    raise RuntimeError(
        "No supported grounded test runner for detected environment: "
        f"{environment}"
    )





def resolve_package_manager_command(
    package_manager: str,
) -> list[str] | None:
    def resolve_executable(name: str) -> str | None:
        if os.name == "nt":
            cmd_path = shutil.which(f"{name}.cmd")

            if cmd_path:
                return cmd_path

        return shutil.which(name)

    if package_manager == "pnpm":
        pnpm_path = resolve_executable("pnpm")

        if pnpm_path:
            return [pnpm_path]

        corepack_path = resolve_executable("corepack")

        if corepack_path:
            return [corepack_path, "pnpm"]

        return None

    if package_manager == "npm":
        npm_path = resolve_executable("npm")

        if npm_path:
            return [npm_path]

        return None

    if package_manager == "bun":
        bun_path = resolve_executable("bun")

        if bun_path:
            return [bun_path]

        return None

    if package_manager == "yarn":
        yarn_path = resolve_executable("yarn")

        if yarn_path:
            return [yarn_path]

        corepack_path = resolve_executable("corepack")

        if corepack_path:
            return [corepack_path, "yarn"]

        return None

    return None





def run_bun_test_targets(
    workspace_path: str,
    test_targets: list[str],
    timeout_seconds: int = 120,
) -> dict:
    workspace = Path(workspace_path).resolve()

    if not workspace.is_dir():
        raise RuntimeError(
            f"Test workspace does not exist: {workspace_path}"
        )

    if not test_targets:
        raise ValueError(
            "Cannot build Bun test command without test targets."
        )

    allowed_extensions = (
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".mjs",
        ".cjs",
    )

    validated_targets: list[str] = []

    for target in test_targets:
        if not target or target != target.strip():
            raise ValueError(f"Invalid Bun test target: {target!r}")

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
            raise ValueError(
                f"Unsafe Bun test target: {target!r}"
            )

        if not target.endswith(allowed_extensions):
            raise ValueError(
                "Bun test target must reference a JS/TS test file: "
                f"{target!r}"
            )

        relative_path = Path(target)

        if relative_path.is_absolute():
            raise ValueError(
                f"Absolute test paths are not allowed: {target!r}"
            )

        resolved_file = (workspace / relative_path).resolve()

        try:
            resolved_file.relative_to(workspace)
        except ValueError as exc:
            raise ValueError(
                f"Test target escapes workspace: {target!r}"
            ) from exc

        if not resolved_file.is_file():
            raise ValueError(
                f"Test target does not exist: {target!r}"
            )

        validated_targets.append(target)

    bun_command = resolve_package_manager_command("bun")

    if bun_command is None:
        raise FileNotFoundError(
            "bun is not available in the execution environment."
        )

    command = [
        *bun_command,
        "test",
        *validated_targets,
    ]

    try:
        result = subprocess.run(
            command,
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            shell=False,
            env=os.environ.copy(),
        )

        return {
            "command": command,
            "exit_code": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "passed": result.returncode == 0,
            "timed_out": False,
            "total_count": 0,
            "pass_count": 0,
            "fail_count": 0,
            "error_count": 0,
        }

    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""

        if isinstance(stdout, bytes):
            stdout = stdout.decode(
                "utf-8",
                errors="replace",
            )

        if isinstance(stderr, bytes):
            stderr = stderr.decode(
                "utf-8",
                errors="replace",
            )

        return {
            "command": command,
            "exit_code": -1,
            "stdout": stdout,
            "stderr": stderr,
            "passed": False,
            "timed_out": True,
            "total_count": 0,
            "pass_count": 0,
            "fail_count": 0,
            "error_count": 0,
        }
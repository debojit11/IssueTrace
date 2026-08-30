import json

import pytest

from issue_agent.test_runner import (
    build_pytest_command,
    detect_test_environment,
)
from issue_agent.nodes.testing import (
    select_test_candidate_contents,
    is_test_dependency_unavailable,
    filter_grounded_test_targets,
)


def test_pytest_target_cannot_escape_workspace(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside_test = tmp_path / "test_outside.py"
    outside_test.write_text("def test_example(): pass\n")

    with pytest.raises(ValueError, match="escapes workspace"):
        build_pytest_command(
            str(workspace),
            ["../test_outside.py"],
        )


def test_detects_pytest_environment(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        "[tool.pytest.ini_options]\n",
    )

    assert detect_test_environment(str(tmp_path)) == {
        "language_family": "python",
        "test_runner": "pytest",
        "package_manager": "",
    }


def test_detects_vitest_and_pnpm_environment(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({
        "scripts": {"test": "vitest"},
        "devDependencies": {"vitest": "latest"},
    }))
    (tmp_path / "pnpm-lock.yaml").write_text("lockfileVersion: '9.0'\n")

    assert detect_test_environment(str(tmp_path)) == {
        "language_family": "javascript",
        "test_runner": "vitest",
        "package_manager": "pnpm",
    }


def test_test_candidate_evidence_is_relevant_and_bounded():
    snapshot = {
        "tests/test_envvar.py": "envvar = 'EXAMPLE'\n" * 20,
        "tests/test_unrelated.py": "assert True\n",
        "tests/test_other_envvar.py": "assert envvar\n",
    }

    candidates = select_test_candidate_contents(
        snapshot,
        list(snapshot),
        ["Restore envvar resolution"],
        max_files=1,
        max_chars=30,
    )

    assert list(candidates) == ["tests/test_envvar.py"]
    assert len(candidates["tests/test_envvar.py"]) == 30


def test_dependency_error_embedded_in_pytest_stdout_is_infrastructure():
    assert is_test_dependency_unavailable({
        "exit_code": 1,
        "stdout": "python.exe: No module named coverage",
        "stderr": "",
    }) is True


def test_test_targets_require_supplied_source_evidence():
    assert filter_grounded_test_targets(
        [
            "tests/test_visible.py::test_case",
            "tests/test_invented.py",
        ],
        {
            "tests/test_visible.py": "def test_case(): pass\n",
        },
    ) == ["tests/test_visible.py::test_case"]

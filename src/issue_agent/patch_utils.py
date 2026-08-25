import difflib


def build_unified_diff(
    original_content: str,
    modified_content: str,
    target_file: str,
) -> str:
    """
    Build a syntactically valid unified diff for one repository file.
    """

    diff_lines = difflib.unified_diff(
        original_content.splitlines(),
        modified_content.splitlines(),
        fromfile=f"a/{target_file}",
        tofile=f"b/{target_file}",
        lineterm="",
    )

    diff = "\n".join(diff_lines)

    if diff:
        diff += "\n"

    return diff
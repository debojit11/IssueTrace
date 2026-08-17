from issue_agent.mock_data import MOCK_REPOSITORY


def search_repository(query: str) -> list[str]:
    """
    Search repository file paths and file contents
    for the given text query.
    """

    query_lower = query.lower()

    matches = []

    for path, content in MOCK_REPOSITORY["files"].items():
        searchable_text = (path.lower() + "\n" + content.lower())

        if query_lower in searchable_text:
            matches.append(path)

    return matches


def read_file(path: str) -> str:
    """
    Return the contents of a repository file.
    """

    files = MOCK_REPOSITORY["files"]

    if path not in files:
        raise ValueError(f"File not found: {path}")

    return files[path]


def find_tests(query: str) -> list[str]:
    """
    Search only test files.
    """

    query_lower = query.lower()

    matches = []

    for path, content in MOCK_REPOSITORY["files"].items():

        if not (
            path.startswith("tests/") or "test" in path.lower()):
            continue

        searchable_text = (path.lower() + "\n" + content.lower())

        if query_lower in searchable_text:
            matches.append(path)

    return matches
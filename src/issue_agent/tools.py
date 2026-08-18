from issue_agent.github_client import (get_file_content, search_repository_code,)


def search_repository(repo_url: str, query: str,) -> list[str]:
    """
    Search the real GitHub repository for relevant code.
    """

    return search_repository_code(repo_url, query,)


def read_file(repo_url: str, path: str,) -> str:
    """
    Return the contents of a repository file
    from the real GitHub repository.
    """

    return get_file_content( repo_url, path)


def find_tests(repo_url: str, query: str, repo_files: list[str],) -> list[str]:
    """
    Find likely test files related to the query.
    """

    test_files = [path for path in repo_files
        if (
            path.startswith("tests/")
            or "/tests/" in path.lower()
            or "/test/" in path.lower()
            or "test_" in path.lower()
            or path.lower().endswith("test.php")
            or path.lower().endswith("test.py")
            or ".spec." in path.lower()
            or ".test." in path.lower()
        )
    ]

    query_terms = [term.lower() for term in query.split() if len(term) > 2]

    scored_matches = []

    for path in test_files:
        path_lower = path.lower()

        score = sum(1 for term in query_terms if term in path_lower)

        if score > 0:
            scored_matches.append((score, path))

    scored_matches.sort(
        key=lambda item: (-item[0], item[1],))

    return [path for _, path in scored_matches[:20]]
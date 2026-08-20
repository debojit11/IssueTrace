from issue_agent.github_client import (get_file_content, search_repository_code, get_repository_snapshot)




def search_repository(repo_url: str, query: str,) -> list[str]:
    """
    Search the real GitHub repository for relevant code.
    """

    return search_repository_code(repo_url, query,)


def read_file(repo_url: str, path: str, ref: str | None = None,) -> str:
    """
    Return the contents of a repository file
    from the real GitHub repository.
    """

    return get_file_content( repo_url, path, ref=ref,)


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



def search_repository_at_ref(repo_url: str, ref: str, query: str, repo_files: list[str], limit: int = 10,) -> list[str]:
    """
    Search repository contents at an exact historical ref.

    Returns ranked paths with small matching snippets so the planner
    can distinguish implementation code from docs/tests/examples.
    """

    snapshot = get_repository_snapshot(
        repo_url,
        ref,
    )

    query_lower = query.lower().strip()

    query_terms = [
        term.lower()
        for term in (
            query
            .replace("(", " ")
            .replace(")", " ")
            .replace(":", " ")
            .split()
        )
        if len(term) > 2
    ]

    source_extensions = {
        ".py", ".ts", ".tsx", ".js", ".jsx",
        ".mjs", ".cjs",
        ".go", ".rs", ".java", ".kt", ".kts",
        ".c", ".cpp", ".cc", ".h", ".hpp",
        ".cs", ".rb", ".php", ".swift",
        ".sh", ".bash", ".zsh",
    }

    scored_matches = []

    for path, content in snapshot.items():
        path_lower = path.lower()
        content_lower = content.lower()

        extension = (
            "." + path_lower.rsplit(".", 1)[-1]
            if "." in path_lower
            else ""
        )

        is_source_file = extension in source_extensions

        is_test_file = (
            path_lower.startswith("tests/")
            or "/tests/" in path_lower
            or "/test/" in path_lower
            or "test_" in path_lower
            or ".test." in path_lower
            or ".spec." in path_lower
        )

        is_docs_file = (
            path_lower.startswith("docs/")
            or path_lower.startswith("docs_src/")
            or "/docs/" in path_lower
            or "/docs_src/" in path_lower
        )

        score = 0

        # Prefer implementation code.
        if is_source_file and not is_test_file and not is_docs_file:
            score += 100

        if is_test_file:
            score += 10

        if is_docs_file:
            score -= 50

        # Exact query in source.
        if query_lower and query_lower in content_lower:
            score += 100

        # Exact query in path.
        if query_lower and query_lower in path_lower:
            score += 80

        # Individual query terms.
        for term in query_terms:
            if term in content_lower:
                score += 20

            if term in path_lower:
                score += 10

        if score <= 0:
            continue

        # Find the most useful matching line.
        lines = content.splitlines()

        best_line_index = None

        # First preference: exact full-query match.
        if query_lower:
            for index, line in enumerate(lines):
                if query_lower in line.lower():
                    best_line_index = index
                    break

        # Fallback: first line containing any query term.
        if best_line_index is None:
            for index, line in enumerate(lines):
                line_lower = line.lower()

                if any(
                    term in line_lower
                    for term in query_terms
                ):
                    best_line_index = index
                    break

        snippet = ""

        if best_line_index is not None:
            start = max(0, best_line_index - 1)
            end = min(len(lines), best_line_index + 2)

            snippet_lines = []

            for line_number in range(start, end):
                snippet_lines.append(
                    f"{line_number + 1}: {lines[line_number].strip()}"
                )

            snippet = "\n".join(snippet_lines)

        scored_matches.append(
            (
                score,
                path,
                snippet,
            )
        )

    scored_matches.sort(
        key=lambda item: (
            -item[0],
            item[1],
        )
    )

    results = []

    for _, path, snippet in scored_matches[:limit]:
        if snippet:
            results.append(
                f"{path}\n{snippet}"
            )
        else:
            results.append(path)

    return results
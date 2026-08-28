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



def search_repository_at_ref(
    repo_url: str,
    ref: str,
    query: str,
    limit: int = 10,
) -> list[str]:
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

        exact_content_match = (
            bool(query_lower)
            and query_lower in content_lower
        )

        exact_path_match = (
            bool(query_lower)
            and query_lower in path_lower
        )

        matching_terms = [
            term
            for term in query_terms
            if term in content_lower
            or term in path_lower
        ]

        # A file must actually match the query.
        # Source-file status is only a ranking preference.
        if (
            not exact_content_match
            and not exact_path_match
            and not matching_terms
        ):
            continue

        score = 0

        # Prefer implementation code, but only after establishing
        # that the file genuinely matches the query.
        if (
            is_source_file
            and not is_test_file
            and not is_docs_file
        ):
            score += 100

        if is_test_file:
            score += 10

        if is_docs_file:
            score -= 50

        if exact_content_match:
            score += 100

        if exact_path_match:
            score += 80

        for term in matching_terms:
            if term in content_lower:
                score += 20

            if term in path_lower:
                score += 10

        lines = content.splitlines()

        best_line_index = None
        best_line_score = -1

        for index, line in enumerate(lines):
            line_lower = line.lower()
            line_score = 0

            if query_lower and query_lower in line_lower:
                line_score += 100

            for term in query_terms:
                if term in line_lower:
                    line_score += 10

            stripped = line_lower.strip()

            # Prefer symbol definitions over ordinary references.
            if query_terms:
                last_term = query_terms[-1]

                definition_patterns = (
                    f"class {last_term}",
                    f"def {last_term}",
                    f"function {last_term}",
                    f"interface {last_term}",
                    f"struct {last_term}",
                    f"enum {last_term}",
                )

                if any(
                    pattern in stripped
                    for pattern in definition_patterns
                ):
                    line_score += 150

            if line_score > best_line_score:
                best_line_score = line_score
                best_line_index = index

        # Reward a file containing a strong symbol-definition line.
        if best_line_score >= 150:
            score += 150

        snippet = ""

        if (
            best_line_index is not None
            and best_line_score > 0
        ):
            start = max(
                0,
                best_line_index - 1,
            )

            end = min(
                len(lines),
                best_line_index + 2,
            )

            snippet_lines = []

            for line_number in range(start, end):
                snippet_lines.append(
                    f"{line_number + 1}: "
                    f"{lines[line_number].strip()}"
                )

            snippet = "\n".join(
                snippet_lines
            )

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
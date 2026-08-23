from mcp.server import MCPServer
from issue_agent.github_client import get_repository_tree
from issue_agent.tools import (search_repository, search_repository_at_ref, find_tests,)


mcp = MCPServer("issuetrace-repository-server")


@mcp.tool()
def search_repo(repo_url: str, query: str, ref: str | None = None, limit: int = 10,) -> list[str]:
    """
    Search a repository for relevant source code.

    If ref is provided, search the exact historical repository snapshot.
    Otherwise, use the repository's current GitHub code search.
    """

    if ref:
        tree = get_repository_tree(repo_url, ref=ref,)

        return search_repository_at_ref(repo_url, ref, query, tree["files"], limit=limit,)

    return search_repository(repo_url, query,)


@mcp.tool()
def find_repository_tests(repo_url: str, query: str, ref: str | None = None,) -> list[str]:
    """
    Find likely test files related to a query.
    """

    tree = get_repository_tree(repo_url, ref=ref,)

    return find_tests(repo_url, query, tree["files"],)


@mcp.resource("repo://file/{repo}/{ref}/{path}")
def read_repository_file(repo: str, ref: str, path: str,) -> str:
    """
    Read a repository file.

    Use ref='default' to read from the repository's default branch.
    """

    from issue_agent.github_client import get_file_content

    repo_url = f"https://github.com/{repo}"

    resolved_ref = None if ref == "default" else ref

    return get_file_content(repo_url, path, ref=resolved_ref,)


if __name__ == "__main__":
    mcp.run()
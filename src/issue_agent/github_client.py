import httpx
from dotenv import load_dotenv
import os
import io
import zipfile
import tempfile
from pathlib import Path
from datetime import datetime, timezone
import sys


_historical_snapshot_cache: dict[tuple[str, str], dict[str, str],] = {}
_historical_archive_cache: dict[tuple[str, str], bytes,] = {}

load_dotenv()

GITHUB_API_BASE = "https://api.github.com"
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")


def print_github_rate_limit(response: httpx.Response,) -> None:
    limit = response.headers.get("x-ratelimit-limit")
    remaining = response.headers.get("x-ratelimit-remaining")
    reset = response.headers.get("x-ratelimit-reset")

    reset_display = reset

    if reset and reset.isdigit():
        reset_time = datetime.fromtimestamp(int(reset), tz=timezone.utc,)
        reset_display = reset_time.isoformat()

    print(
        "[GitHub rate limit] "
        f"limit={limit}, "
        f"remaining={remaining}, "
        f"reset={reset_display}",
        file=sys.stderr,
    )



def get_repository_archive(repo_url: str, ref: str,) -> bytes:
    """
    Download the full GitHub repository archive for an exact ref.

    The raw ZIP bytes are cached in memory for the lifetime of the process.
    """

    cache_key = (repo_url, ref)

    if cache_key in _historical_archive_cache:
        return _historical_archive_cache[cache_key]

    owner, repo = parse_repo_url(repo_url)

    url = (
        f"https://codeload.github.com/"
        f"{owner}/{repo}/zip/{ref}"
    )

    response = httpx.get(url, timeout=60.0, follow_redirects=True,)
    response.raise_for_status()

    archive_bytes = response.content

    _historical_archive_cache[cache_key] = archive_bytes

    return archive_bytes


def materialize_repository_workspace(repo_url: str, ref: str,) -> str:
    """
    Extract the full repository snapshot for an exact ref into
    a new isolated temporary workspace.

    Returns the path to the extracted repository root.
    """

    archive_bytes = get_repository_archive(repo_url, ref,)

    workspace_dir = Path(tempfile.mkdtemp(prefix="issuetrace-test-"))

    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        archive.extractall(workspace_dir)

    extracted_roots = [path for path in workspace_dir.iterdir() if path.is_dir()]

    if len(extracted_roots) != 1:
        raise RuntimeError("Expected exactly one repository root inside GitHub archive.")

    return str(extracted_roots[0])


def get_repository_snapshot(repo_url: str, ref: str,) -> dict[str, str]:
    """
    Download a public GitHub repository snapshot at an exact ref
    and return searchable text files as {path: content}.

    The snapshot is cached in memory for the lifetime of the process.
    """

    cache_key = (repo_url, ref)

    if cache_key in _historical_snapshot_cache:
        return _historical_snapshot_cache[cache_key]

    archive_bytes = get_repository_archive(repo_url, ref,)

    searchable_extensions = {
        ".py",
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".mjs",
        ".cjs",
        ".go",
        ".rs",
        ".java",
        ".kt",
        ".kts",
        ".c",
        ".cpp",
        ".cc",
        ".h",
        ".hpp",
        ".cs",
        ".rb",
        ".php",
        ".swift",
        ".sh",
        ".bash",
        ".zsh",
        ".toml",
        ".yaml",
        ".yml",
        ".json",
        ".md",
    }

    ignored_path_parts = {
        "node_modules",
        "vendor",
        "dist",
        "build",
        ".git",
        ".next",
        "coverage",
    }

    files: dict[str, str] = {}

    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        for member in archive.infolist():
            if member.is_dir():
                continue

            # GitHub archives contain one generated root directory.
            parts = member.filename.split("/", 1)

            if len(parts) != 2:
                continue

            path = parts[1]

            path_lower = path.lower()

            if any( part in ignored_path_parts for part in path_lower.split("/")):
                continue

            extension = ("." + path_lower.rsplit(".", 1)[-1] if "." in path_lower else "")

            if extension not in searchable_extensions:
                continue

            try:
                content = archive.read(member).decode("utf-8", errors="replace",)
            except Exception:
                continue

            files[path] = content

    _historical_snapshot_cache[cache_key] = files

    return files


def get_github_headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2026-03-10",
    }

    if GITHUB_TOKEN:
        headers["Authorization"] = (f"Bearer {GITHUB_TOKEN}")

    return headers


def parse_repo_url(repo_url: str) -> tuple[str, str]:
    prefix = "https://github.com/"

    if not repo_url.startswith(prefix):
        raise ValueError(
            "Repository URL must start with "
            "'https://github.com/'."
        )

    repo_path = repo_url[len(prefix):].strip("/")

    parts = repo_path.split("/")

    if len(parts) != 2:
        raise ValueError(
            "Repository URL must have the form "
            "'https://github.com/owner/repo'."
        )

    owner, repo = parts

    return owner, repo


def get_issue(repo_url: str, issue_number: int,) -> dict:
    owner, repo = parse_repo_url(repo_url)

    issue_url = (
        f"{GITHUB_API_BASE}/repos/"
        f"{owner}/{repo}/issues/{issue_number}"
    )

    response = httpx.get(issue_url, headers=get_github_headers(), timeout=20.0,)

    response.raise_for_status()

    data = response.json()

    if "pull_request" in data:
        raise ValueError(f"Issue #{issue_number} is a pull request.")

    comments_url = (
        f"{GITHUB_API_BASE}/repos/"
        f"{owner}/{repo}/issues/{issue_number}/comments"
    )

    comments_response = httpx.get(comments_url, headers=get_github_headers(), timeout=20.0,)

    comments_response.raise_for_status()

    comments_data = comments_response.json()

    comments = [
        {
            "author": comment["user"]["login"],
            "body": comment["body"] or "",
        }
        for comment in comments_data
    ]

    return {
        "number": data["number"],
        "title": data["title"],
        "body": data["body"] or "",
        "state": data["state"],
        "html_url": data["html_url"],
        "comments": comments,
    }


def get_repository_tree(
    repo_url: str,
    ref: str | None = None,
) -> dict:
    owner, repo = parse_repo_url(repo_url)

    repo_response = httpx.get(
        f"{GITHUB_API_BASE}/repos/{owner}/{repo}",
        headers=get_github_headers(),
        timeout=20.0,
    )

    print_github_rate_limit(repo_response)
    repo_response.raise_for_status()

    repo_data = repo_response.json()

    default_branch = repo_data["default_branch"]
    target_ref = ref or default_branch

    tree_response = httpx.get(
        (
            f"{GITHUB_API_BASE}/repos/"
            f"{owner}/{repo}/git/trees/"
            f"{target_ref}"
        ),
        params={"recursive": "1",},
        headers=get_github_headers(),
        timeout=30.0,
    )

    print_github_rate_limit(tree_response)
    tree_response.raise_for_status()

    tree_data = tree_response.json()

    files = [item["path"] for item in tree_data["tree"] if item["type"] == "blob"]

    return {
        "name": repo_data["name"],
        "default_branch": default_branch,
        "files": files,
    }


def get_file_content(repo_url: str, path: str, ref: str | None = None,) -> str:
    owner, repo = parse_repo_url(repo_url)

    url = (
        f"{GITHUB_API_BASE}/repos/"
        f"{owner}/{repo}/contents/{path}"
    )

    params = {}

    if ref:
        params["ref"] = ref

    headers = get_github_headers()
    headers["Accept"] = "application/vnd.github.raw+json"

    response = httpx.get(url, headers=headers, timeout=20.0, params=params,)

    print_github_rate_limit(response)
    response.raise_for_status()

    return response.text


def search_repository_code(repo_url: str, query: str, limit: int = 10,) -> list[str]:
    owner, repo = parse_repo_url(repo_url)

    url = f"{GITHUB_API_BASE}/search/code"

    response = httpx.get(
        url,
        params={
            "q": f"{query} repo:{owner}/{repo}",
            "per_page": limit,
        },
        headers=get_github_headers(),
        timeout=20.0,
    )

    response.raise_for_status()

    data = response.json()

    return [item["path"] for item in data.get("items", [])]



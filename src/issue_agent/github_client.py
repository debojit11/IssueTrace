import httpx
from dotenv import load_dotenv
import os


load_dotenv()

GITHUB_API_BASE = "https://api.github.com"
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")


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


def get_issue(
    repo_url: str,
    issue_number: int,
) -> dict:
    owner, repo = parse_repo_url(repo_url)

    issue_url = (
        f"{GITHUB_API_BASE}/repos/"
        f"{owner}/{repo}/issues/{issue_number}"
    )

    response = httpx.get(
        issue_url,
        headers=get_github_headers(),
        timeout=20.0,
    )

    response.raise_for_status()

    data = response.json()

    if "pull_request" in data:
        raise ValueError(
            f"Issue #{issue_number} is a pull request."
        )

    comments_url = (
        f"{GITHUB_API_BASE}/repos/"
        f"{owner}/{repo}/issues/{issue_number}/comments"
    )

    comments_response = httpx.get(
        comments_url,
        headers=get_github_headers(),
        timeout=20.0,
    )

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


def get_repository_tree(repo_url: str,) -> dict:
    owner, repo = parse_repo_url(repo_url)

    repo_response = httpx.get(
        f"{GITHUB_API_BASE}/repos/{owner}/{repo}",
        headers={
            "Accept": "application/vnd.github+json",
        },
        timeout=20.0,
    )

    repo_response.raise_for_status()

    repo_data = repo_response.json()

    default_branch = repo_data["default_branch"]

    tree_response = httpx.get(
        (
            f"{GITHUB_API_BASE}/repos/"
            f"{owner}/{repo}/git/trees/"
            f"{default_branch}"
        ),
        params={"recursive": "1",},
        headers={"Accept": "application/vnd.github+json",},
        timeout=30.0,
    )

    tree_response.raise_for_status()

    tree_data = tree_response.json()

    files = [item["path"] for item in tree_data["tree"] if item["type"] == "blob"]

    return {
        "name": repo_data["name"],
        "default_branch": default_branch,
        "files": files,
    }


def get_file_content(repo_url: str, path: str,) -> str:
    owner, repo = parse_repo_url(repo_url)

    url = (
        f"{GITHUB_API_BASE}/repos/"
        f"{owner}/{repo}/contents/{path}"
    )

    response = httpx.get(
        url,
        headers={
            "Accept": "application/vnd.github.raw+json",
        },
        timeout=20.0,
    )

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
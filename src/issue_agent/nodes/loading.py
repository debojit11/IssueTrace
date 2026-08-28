from issue_agent.state import IssueAgentState
from issue_agent.github_client import (
    get_issue,
    get_repository_tree,
)




def load_issue(state: IssueAgentState):
    print("\n[load_issue]")
    print(
        f"Loading issue #{state['issue_number']} "
        f"from {state['repo_url']}"
    )

    issue = get_issue(state["repo_url"], state["issue_number"],)

    print("Loaded:", issue["title"])

    issue_comments = ([] if state["evaluation_mode"] else issue["comments"])

    if state["evaluation_mode"]:
        print("Evaluation mode: issue comments excluded")

    return {
        "issue_title": issue["title"],
        "issue_body": issue["body"],
        "issue_comments": issue_comments,
        "status": "issue_loaded",
    }


def load_repository(state: IssueAgentState):
    print("\n[load_repository]")

    print(
        f"Loading repository metadata for "
        f"{state['repo_url']}"
    )

    if state["repo_ref"]:
        print("Repository ref:", state["repo_ref"])

    repository = get_repository_tree(state["repo_url"], ref=state["repo_ref"] or None,)

    print("Repository:", repository["name"])
    print("Files discovered:", len(repository["files"]))

    return {
        "repo_name": repository["name"],
        "repo_files": repository["files"],
        "status": "repository_loaded",
    }
from issue_agent.graph import graph


def main():
    initial_state = {
        "repo_url": "https://github.com/example/demo-auth-api",
        "issue_number": 42,

        "issue_title": "",
        "issue_body": "",

        "repo_name": "",
        "repo_files": [],

        "issue_type": "",
        "symptoms": [],
        "expected_behavior": "",
        "actual_behavior": "",
        "error_clues": [],
        "reproduction_clues": [],

        "investigation_action": "",
        "investigation_target": "",
        "investigation_reason": "",
        "tool_result": "",

        "investigation_history": [],
        "investigation_round": 0,
        "max_investigation_rounds": 3,

        "status": "started",
    }

    result = graph.invoke(
        initial_state
    )

    print("\n" + "=" * 60)
    print("FINAL STATE")
    print("=" * 60)

    print("Repository:", result["repo_name"],)

    print("Issue:", result["issue_title"],)

    print("Files:", result["repo_files"],)

    print("Status:", result["status"],)

    print("Issue type:", result["issue_type"],)

    print("Symptoms:", result["symptoms"],)

    print("Expected:", result["expected_behavior"],)

    print("Actual:", result["actual_behavior"],)

    print("Error clues:", result["error_clues"],)

    print("Reproduction clues:", result["reproduction_clues"],)

    print("Investigation action:", result["investigation_action"],)

    print("Investigation target:", result["investigation_target"],)

    print("Investigation reason:", result["investigation_reason"],)

    print("Tool result:", result["tool_result"],)

    print("\nInvestigation rounds:", result["investigation_round"],)

    print("\nINVESTIGATION HISTORY")
    print("-" * 60)

    for index, observation in enumerate(result["investigation_history"], start=1,):
        print(f"\nROUND {index}")
        print(observation)


if __name__ == "__main__":
    main()
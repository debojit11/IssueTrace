from issue_agent.graph import builder, mcp_client
from langgraph.types import Command
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
import asyncio


async def main():
    initial_state = {
        "repo_url": "https://github.com/fastapi/typer",
        "repo_ref": "959a356fec72cedcfd4ee3f84790789f8e961989",
        "issue_number": 1787,
        "evaluation_mode": True,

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
        "max_investigation_rounds": 4,

        "root_cause_hypothesis": "",
        "supporting_evidence": [],
        "contradicting_evidence": [],
        "inferences": [],
        "missing_evidence": [],
        "confidence": "",

        "enough_evidence": False,
        "evidence_assessment_reason": "",

        "investigation_complete": False,
        "stop_reason": "",

        "fix_summary": "",
        "files_to_modify": [],
        "recommended_changes": [],
        "assumption_dependent_changes": [],
        "tests_to_add_or_update": [],
        "fix_risks": [],
        "open_questions": [],
        "implementation_confidence": "",
        "candidate_files_to_modify": [],
        "inspected_files": [],

        "fix_plan_revision_round": 0,
        "max_fix_plan_revisions": 2,

        "fix_plan_investigation_round": 0,
        "max_fix_plan_investigations": 2,

        "review_decision": "",
        "review_feedback": "",

        "status": "started",
    }

    config = {"configurable": {"thread_id": "typer-1787-v2-patch-8",}}

    resume = False

    async with AsyncSqliteSaver.from_conn_string("issuetrace_checkpoints.sqlite") as checkpointer:
        graph = builder.compile(checkpointer=checkpointer,)

        await mcp_client.connect()

        try:
            graph_input = None if resume else initial_state
            result = await graph.ainvoke( graph_input, config=config,)

            snapshot = await graph.aget_state(config)

            print("\nCHECKPOINT STATE")
            print("-" * 60)
            print("Status:", snapshot.values["status"])
            print("Investigation round:", snapshot.values["investigation_round"],)
            print("Next nodes:", snapshot.next)

            while "__interrupt__" in result:
                print("\nGRAPH PAUSED FOR HUMAN REVIEW")
                print("-" * 60)

                print("\nHUMAN REVIEW")
                print("-" * 60)

                decision = input("Decision [approve/reject/investigate_more]: ").strip().lower()

                while decision not in {"approve", "reject", "investigate_more",}:
                    print(
                        "Invalid decision. Please enter "
                        "'approve', 'reject', or 'investigate_more'."
                    )

                    decision = input("Decision [approve/reject/investigate_more]: ").strip().lower()

                feedback = input("Feedback (optional): ").strip()

                print("\nRESUMING GRAPH")
                print("-" * 60)

                result = await graph.ainvoke(
                    Command(
                        resume={
                            "decision": decision,
                            "feedback": feedback,
                        }
                    ),
                    config=config,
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


            print("\nROOT-CAUSE ANALYSIS")
            print("-" * 60)

            print("Hypothesis:", result["root_cause_hypothesis"],)

            print("Confidence:", result["confidence"],)

            print("Supporting evidence:", result["supporting_evidence"],)

            print("Contradicting evidence:", result["contradicting_evidence"],)

            print("Missing evidence:", result["missing_evidence"],)

            print("Enough evidence:", result["enough_evidence"],)

            print("Assessment:", result["evidence_assessment_reason"],)


            print("\nFIX PLAN")
            print("-" * 60)

            print("Summary:", result["fix_summary"],)

            print("Files definitely to modify:", result["files_to_modify"],)

            print("Candidate files to modify:", result["candidate_files_to_modify"],)

            print("Recommended changes:", result["recommended_changes"],)

            print("Assumption-dependent changes:", result["assumption_dependent_changes"],)

            print("Tests:", result["tests_to_add_or_update"],)

            print("Risks:", result["fix_risks"],)

            print("Open questions:", result["open_questions"],)

            print("Implementation confidence:", result["implementation_confidence"],)

        finally:
            await mcp_client.close()

if __name__ == "__main__":
    asyncio.run(main())
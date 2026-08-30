from issue_agent.graph import builder
from langgraph.types import Command
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
import asyncio
import argparse
from datetime import datetime, timezone
from issue_agent.mcp_runtime import mcp_client


BENCHMARK_CASES = {
    "typer": {
        "repo_url": "https://github.com/fastapi/typer",
        "repo_ref": "959a356fec72cedcfd4ee3f84790789f8e961989",
        "issue_number": 1787,
    },
    "dockhand": {
        "repo_url": "https://github.com/Finsys/dockhand",
        "repo_ref": "v1.0.32",
        "issue_number": 1162,
    },
    "skills": {
        "repo_url": "https://github.com/vercel-labs/skills",
        "repo_ref": "65658a84d05961bbd0e2ea1afedb976946131315",
        "issue_number": 1808,
    },
}


async def main(case_name, thread_id, resume=False):
    benchmark = BENCHMARK_CASES[case_name]

    initial_state = {
        # User input
        "repo_url": benchmark["repo_url"],
        "repo_ref": benchmark["repo_ref"],
        "issue_number": benchmark["issue_number"],
        "evaluation_mode": True,

        # Issue data
        "issue_title": "",
        "issue_body": "",
        "issue_comments": [],

        # Repository data
        "repo_name": "",
        "repo_files": [],

        # Issue triage
        "issue_type": "",
        "symptoms": [],
        "expected_behavior": "",
        "actual_behavior": "",
        "error_clues": [],
        "reproduction_clues": [],

        # Investigation planning
        "investigation_action": "",
        "investigation_target": "",
        "investigation_reason": "",

        # Latest tool observation
        "tool_result": "",

        # Investigation state
        "investigation_history": [],
        "evidence_history": [],
        "failed_read_targets": [],
        "investigation_round": 0,
        "max_investigation_rounds": 6,
        "last_search_candidate_files": [],
        "evidence_round": 0,
        "max_evidence_rounds": 4,

        # Root-cause analysis
        "root_cause_hypothesis": "",
        "supporting_evidence": [],
        "contradicting_evidence": [],
        "inferences": [],
        "missing_evidence": [],
        "confidence": "",
        "hypothesis_contradicted": False,

        # Previous root-cause snapshot
        "previous_root_cause_hypothesis": "",
        "previous_supporting_evidence": [],
        "previous_contradicting_evidence": [],
        "previous_inferences": [],
        "previous_missing_evidence": [],
        "previous_confidence": "",

        # Evidence assessment
        "enough_evidence": False,
        "evidence_assessment_reason": "",

        # Investigation completion
        "investigation_complete": False,
        "stop_reason": "",

        # Constraint analysis
        "confirmed_invariants": [],
        "inferred_constraints": [],
        "compatibility_requirements": [],
        "preservation_requirements": [],
        "risky_assumptions": [],
        "additional_constraint_evidence_needed": [],
        "constraint_confidence": "",

        # Fix strategy evaluation
        "candidate_fix_strategies": [],
        "rejected_fix_strategies": [],
        "selected_fix_strategy": "",
        "fix_strategy_selection_reason": "",
        "unresolved_fix_strategy_risks": [],
        "fix_strategy_confidence": "",

        # Fix planning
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

        # Fix plan audit
        "unsupported_modification_files": [],
        "unsupported_implementation_details": [],
        "scope_expansion_issues": [],
        "violated_constraints": [],
        "missing_risks_or_questions": [],
        "fix_plan_confidence_mismatch": "",
        "fix_plan_approved": False,
        "fix_plan_revision_instructions": [],

        # Fix plan revision control
        "fix_plan_revision_round": 0,
        "max_fix_plan_revisions": 2,

        # Fix plan audit escalation
        "fix_plan_needs_more_investigation": False,
        "fix_plan_investigation_requests": [],

        # Fix-plan audit investigation control
        "fix_plan_investigation_round": 0,
        "max_fix_plan_investigations": 2,
        "audit_investigation_active": False,
        "active_audit_request": "",
        "resolved_audit_requests": [],
        "resolved_audit_evidence": [],

        # Fix-plan evidence boundary
        "fix_plan_blocked": False,
        "fix_plan_block_reason": "",

        # Patch generation
        "patch_target_file": "",
        "patch_change_summary": "",
        "generated_patch": "",
        "patch_evidence_basis": [],
        "patch_risks": [],
        "patch_confidence": "",
        "patch_generation_status": "",

        # Patch validation
        "patch_target_allowed": False,
        "patch_unified_diff_valid": False,
        "patch_matches_fix_plan": False,
        "patch_preserves_constraints": False,
        "patch_unsupported_changes": [],
        "patch_scope_violations": [],
        "patch_validation_issues": [],
        "patch_validation_approved": False,

        # Controlled test planning
        "test_targets": [],
        "test_reason": "",
        "test_selection_confidence": "",

        # Isolated test workspace
        "test_workspace_path": "",
        "test_workspace_status": "",
        "test_patch_applied": False,

        # Controlled test execution
        "test_command": [],
        "test_exit_code": -1,
        "test_stdout": "",
        "test_stderr": "",
        "test_passed": False,
        "test_timed_out": False,
        "test_execution_status": "",
        "test_total_count": 0,
        "test_pass_count": 0,
        "test_fail_count": 0,
        "test_error_count": 0,

        # Patch evaluation / regression analysis
        "test_evidence_summary": "",
        "behavior_validated": [],
        "unvalidated_behavior": [],
        "regression_risks": [],
        "environment_or_infrastructure_issues": [],
        "additional_validation_needed": [],
        "patch_validation_confidence": "",
        "ready_for_human_patch_review": False,

        # Human patch review
        "patch_review_decision": "",
        "patch_review_feedback": "",

        # Human review
        "review_decision": "",
        "review_feedback": "",

        # Workflow status
        "status": "started",
    }

    config = {"configurable": {"thread_id": thread_id,}}

    print("Benchmark case:", case_name)
    print("Thread ID:", thread_id)
    print("Resume:", resume)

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

                interrupt_payload = result["__interrupt__"][0].value
                review_type = interrupt_payload.get("type", "")

                print("\nHUMAN REVIEW")
                print("-" * 60)

                if review_type == "fix_plan_review":
                    allowed_decisions = {"approve", "reject", "investigate_more",}

                    prompt = ("Decision [approve/reject/investigate_more]: ")

                elif review_type == "patch_review":
                    allowed_decisions = {"approve", "reject",}

                    prompt = "Decision [approve/reject]: "

                else:
                    raise ValueError(f"Unknown human review type: {review_type}")

                decision = input(prompt).strip().lower()

                while decision not in allowed_decisions:
                    print("Invalid decision. Please enter one of: " + ", ".join(sorted(allowed_decisions)))

                    decision = input(prompt).strip().lower()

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

            # print("Files:", result["repo_files"],)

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

            # print("Tool result:", result["tool_result"],)

            print("\nInvestigation rounds:", result["investigation_round"],)

            # print("\nINVESTIGATION HISTORY")
            # print("-" * 60)

            # for index, observation in enumerate(result["investigation_history"], start=1,):
            #     print(f"\nROUND {index}")
            #     print(observation)


            print("\nROOT-CAUSE ANALYSIS")
            print("-" * 60)

            print("Hypothesis:", result["root_cause_hypothesis"],)

            print("Confidence:", result["confidence"],)

            print("Supporting evidence:", result["supporting_evidence"],)

            print("Contradicting evidence:", result["contradicting_evidence"],)

            print("Hypothesis contradicted:", result["hypothesis_contradicted"],)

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
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--case",
        choices=BENCHMARK_CASES,
        default="typer",
    )
    parser.add_argument("--thread-id", default="")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    thread_id = args.thread_id or (
        f"{args.case}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    )

    asyncio.run(main(args.case, thread_id, args.resume))

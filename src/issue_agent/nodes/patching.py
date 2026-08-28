from issue_agent.state import IssueAgentState
from issue_agent.llm import model
from issue_agent.models import (PatchProposal,PatchValidation,)
from issue_agent.github_client import get_repository_snapshot
from issue_agent.patch_utils import build_unified_diff
import re



def generate_patch_proposal(state: IssueAgentState):
    print("\n[generate_patch_proposal]")

    confirmed_files = state["files_to_modify"]

    if not confirmed_files:
        print("No confirmed patch target available.")

        return {
            "patch_target_file": "",
            "patch_change_summary": "",
            "generated_patch": "",
            "patch_evidence_basis": [],
            "patch_risks": [],
            "patch_confidence": "low",
            "patch_generation_status": "no_confirmed_patch_target",
            "status": "patch_generation_skipped",
        }

    target_file = confirmed_files[0]

    structured_model = model.with_structured_output(PatchProposal)

    prompt = f"""
You are generating a patch proposal for an approved software fix plan.

Generate a patch for exactly ONE confirmed file.

Confirmed writable files:
{confirmed_files}

Target file:
{target_file}

Approved fix summary:
{state["fix_summary"]}

Recommended changes:
{state["recommended_changes"]}

Assumption-dependent changes:
{state["assumption_dependent_changes"]}

Fix risks:
{state["fix_risks"]}

Open questions:
{state["open_questions"]}

Supporting evidence:
{state["supporting_evidence"]}

Confirmed invariants:
{state["confirmed_invariants"]}

Compatibility requirements:
{state["compatibility_requirements"]}

Preservation requirements:
{state["preservation_requirements"]}

Inspected files:
{state["inspected_files"]}

Rules:

1. target_file must be exactly:
   {target_file}

2. Modify only this file.

3. Do not modify candidate_files_to_modify.

4. Do NOT generate unified-diff syntax.

5. original_snippet must be copied verbatim from the inspected target file.

6. replacement_snippet must contain only the approved modification.

7. Keep the replacement as small as practical. Do not rewrite the whole file.

8. Do not invent unrelated refactors, helpers, APIs, logging, migrations,
   dependencies, or behavior outside the approved fix plan.

9. Preserve all confirmed invariants, compatibility requirements,
   and preservation requirements.

10. If the approved plan does not contain enough evidence to safely write
    an exact source replacement, use low confidence rather than inventing
    implementation details.
"""

    proposal = structured_model.invoke(prompt)

    if proposal.target_file != target_file:
        raise ValueError(
            "Patch proposal targeted an unapproved file: "
            f"{proposal.target_file}"
        )

    snapshot = get_repository_snapshot(state["repo_url"], state["repo_ref"],)

    target_content = snapshot.get(target_file)

    if target_content is None:
        raise ValueError(
            "Confirmed patch target not found in historical snapshot: "
            f"{target_file}"
        )

    original_snippet = proposal.original_snippet

    match_count = target_content.count(original_snippet)

    if match_count == 0:
        raise ValueError("Patch proposal original_snippet does not match the historical target file.")

    if match_count > 1:
        raise ValueError("Patch proposal original_snippet is ambiguous because it appears multiple times in the historical target file.")

    modified_content = target_content.replace(original_snippet, proposal.replacement_snippet, 1,)

    generated_patch = build_unified_diff(target_content, modified_content, target_file,)

    print("Patch target:", proposal.target_file)
    print("Patch confidence:", proposal.confidence)

    return {
        "patch_target_file": proposal.target_file,
        "patch_change_summary": proposal.change_summary,
        "generated_patch": generated_patch,
        "patch_evidence_basis": proposal.evidence_basis,
        "patch_risks": proposal.risks,
        "patch_confidence": proposal.confidence,
        "patch_generation_status": "proposal_generated",
        "status": "patch_proposal_generated",
    }






def validate_patch_structure(patch: str, target_file: str,) -> list[str]:
    issues = []

    if not patch.strip():
        return ["Patch is empty."]

    lines = patch.splitlines()

    expected_old = f"--- a/{target_file}"
    expected_new = f"+++ b/{target_file}"

    if expected_old not in lines:
        issues.append(f"Missing expected old-file header: {expected_old}")

    if expected_new not in lines:
        issues.append(f"Missing expected new-file header: {expected_new}")

    hunk_header_pattern = re.compile(
        r"^@@ -(\d+)(?:,(\d+))? "
        r"\+(\d+)(?:,(\d+))? @@(?: .*)?$"
    )

    hunk_indices = [index for index, line in enumerate(lines) if line.startswith("@@")]

    if not hunk_indices:
        issues.append("Patch does not contain a unified-diff hunk header.")

    for position, hunk_index in enumerate(hunk_indices):
        header = lines[hunk_index]
        match = hunk_header_pattern.fullmatch(header)

        if not match:
            issues.append(
                f"Patch contains invalid unified-diff hunk header: {header!r}")
            continue

        old_count = (int(match.group(2)) if match.group(2) is not None else 1)
        new_count = (int(match.group(4)) if match.group(4) is not None else 1)

        next_hunk_index = (hunk_indices[position + 1] if position + 1 < len(hunk_indices) else len(lines))

        body = lines[hunk_index + 1:next_hunk_index]

        actual_old_count = 0
        actual_new_count = 0

        for line in body:
            if line == "":
                issues.append("Patch contains an unprefixed empty line inside a unified-diff hunk.")
                continue

            prefix = line[0]

            if prefix == " ":
                actual_old_count += 1
                actual_new_count += 1
            elif prefix == "-":
                actual_old_count += 1
            elif prefix == "+":
                actual_new_count += 1
            elif prefix == "\\":
                # Example:
                # \ No newline at end of file
                continue
            else:
                issues.append(f"Patch contains an invalid hunk line prefix: {line!r}")

        if actual_old_count != old_count:
            issues.append(f"Hunk old-line count does not match its header: expected {old_count}, got {actual_old_count}.")

        if actual_new_count != new_count:
            issues.append(f"Hunk new-line count does not match its header: expected {new_count}, got {actual_new_count}.")

    modified_old_files = [line[6:] for line in lines if line.startswith("--- a/")]

    modified_new_files = [line[6:] for line in lines if line.startswith("+++ b/")]

    touched_files = set(modified_old_files + modified_new_files)

    if touched_files != {target_file}:
        issues.append(f"Patch touches files outside the confirmed target: {sorted(touched_files)}")

    return issues







def validate_patch_proposal(state: IssueAgentState):
    print("\n[validate_patch_proposal]")

    structural_issues = validate_patch_structure(state["generated_patch"], state["patch_target_file"],)

    if state["patch_generation_status"] != "proposal_generated":
        print(
            "Patch validation skipped:",
            state["patch_generation_status"],
        )

        return {
            "patch_target_allowed": False,
            "patch_unified_diff_valid": False,
            "patch_matches_fix_plan": False,
            "patch_preserves_constraints": False,
            "patch_unsupported_changes": [],
            "patch_scope_violations": [],
            "patch_validation_issues": [
                "No patch proposal was generated."
            ],
            "patch_validation_approved": False,
            "status": "patch_validation_skipped",
        }

    structured_model = model.with_structured_output(PatchValidation)

    prompt = f"""
You are validating a proposed software patch against an
already-approved fix plan.

Do not rewrite the patch.
Do not propose a different fix.

Confirmed writable files:
{state["files_to_modify"]}

Patch target:
{state["patch_target_file"]}

Approved fix summary:
{state["fix_summary"]}

Recommended changes:
{state["recommended_changes"]}

Assumption-dependent changes:
{state["assumption_dependent_changes"]}

Fix risks:
{state["fix_risks"]}

Open questions:
{state["open_questions"]}

Confirmed invariants:
{state["confirmed_invariants"]}

Compatibility requirements:
{state["compatibility_requirements"]}

Preservation requirements:
{state["preservation_requirements"]}

Patch evidence basis:
{state["patch_evidence_basis"]}

Patch risks:
{state["patch_risks"]}

Proposed patch:
{state["generated_patch"]}

Rules:

1. The patch may modify only the exact confirmed target file.
2. The target must exist in files_to_modify.
3. The patch must be a valid unified diff.
4. The patch must implement only the approved fix plan.
5. Do not approve unrelated refactors, logging, migrations,
   dependencies, API changes, cleanup, or speculative behavior.
6. The patch must preserve confirmed invariants, compatibility
   requirements, and preservation requirements.
7. Unsupported implementation details must be reported explicitly.
8. approved may be true only if all safety checks pass.
9. A validation failure must be grounded in inspected repository evidence,
   the approved fix plan, or a confirmed constraint.

10. Do not mark preserves_constraints=False because of a hypothetical
    behavior that has not been demonstrated by the provided evidence.

11. If a possible problem is speculative or requires additional source
    inspection to confirm, do not add it to validation_issues.
    Treat it only as an unresolved risk in your reasoning.
    validation_issues must contain only demonstrated patch defects.

12. Distinguish:
    - confirmed contradiction → reject the patch
    - unresolved/speculative risk → report the risk without inventing
      unsupported behavior
"""

    validation = structured_model.invoke(prompt)

    deterministic_structure_valid = not structural_issues

    target_is_confirmed = (state["patch_target_file"] in state["files_to_modify"])

    print("Target allowed:", validation.target_allowed)
    print("Unified diff valid:", validation.unified_diff_valid)
    print("Matches fix plan:", validation.matches_fix_plan)
    print("Preserves constraints:", validation.preserves_constraints)
    print("Unsupported changes:", validation.unsupported_changes)
    print("Scope violations:", validation.scope_violations)
    print("Validation issues:", validation.validation_issues)
    print("Deterministic structural issues:", structural_issues)
    print("Target confirmed deterministically:", target_is_confirmed)

    final_patch_approved = all(
        [
            deterministic_structure_valid,
            target_is_confirmed,
            validation.approved,
            validation.target_allowed,
            validation.unified_diff_valid,
            validation.matches_fix_plan,
            validation.preserves_constraints,
            not validation.unsupported_changes,
            not validation.scope_violations,
            not validation.validation_issues,
        ]
    )

    print("Patch approved:", final_patch_approved)

    return {
        "patch_target_allowed": (validation.target_allowed and target_is_confirmed),
        "patch_unified_diff_valid": (validation.unified_diff_valid and deterministic_structure_valid),
        "patch_matches_fix_plan": (validation.matches_fix_plan),
        "patch_preserves_constraints": (validation.preserves_constraints),
        "patch_unsupported_changes": (validation.unsupported_changes),
        "patch_scope_violations": (validation.scope_violations),
        "patch_validation_issues": (validation.validation_issues + structural_issues),
        "patch_validation_approved": final_patch_approved,
        "status": "patch_validated",
    }
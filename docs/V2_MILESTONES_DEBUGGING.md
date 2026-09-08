# IssueTrace V2 — Controlled Patch/Test Workflow: Milestones 1–10

This document records the engineering design, debugging, failures, and fixes introduced while extending the frozen IssueTrace V1 investigation system into a controlled V2 patch-and-test workflow.

IssueTrace uses one shared-state LangGraph workflow with role-specialized nodes, rather than independently collaborating agents.

V1 remains the evidence-grounded investigation foundation. V2 adds a stricter sequence:

```text
deeper reasoning
→ safer fix plan
→ patch proposal
→ deterministic validation
→ isolated execution
→ test evidence
→ human-controlled next steps
```

At the time of this document:

- V2 Milestones 1–9 are complete.
- Milestone 9 includes the final evidence, patch, testing, and workflow-stabilization work.
- Branch / pull-request creation remains optional, paused, and deferred to Milestone 10.

The guiding safety principle is that adding write-oriented capabilities must not weaken the evidence discipline established in V1.

---

# V2 Design Boundary

V2 does **not** reinterpret human approval as permission to modify arbitrary repository files.

The core invariants are:

1. only `files_to_modify` are writable patch targets,
2. `candidate_files_to_modify` remain non-writable,
3. patch generation must remain grounded in inspected repository evidence,
4. the original/historical retrieval snapshot is never modified,
5. runtime validation occurs only inside an isolated exact-ref workspace,
6. the LLM never controls arbitrary shell commands,
7. dependencies are never installed automatically,
8. test execution is bounded and its raw evidence is captured,
9. patch/test evidence does not self-approve a repository change.

---

# Milestone 1 — Constraint / Invariant Discovery

## Goal

Address the largest remaining V1 weakness:

> the agent could identify the concrete failure mechanism but still miss broader invariants, compatibility requirements, preservation constraints, or maintainer-specific design decisions.

The first V2 step therefore happens **before** strategy selection and fix planning.

## Structured output

`ConstraintAnalysis` records:

```text
confirmed_invariants
inferred_constraints
compatibility_requirements
preservation_requirements
risky_assumptions
additional_evidence_needed
confidence
```

These fields were added to graph state as the current constraint-analysis result.

## Why this was needed

The V1 benchmark showed two representative failures.

### Dockhand #1162

IssueTrace correctly identified the copy-over mechanism that left stale files behind, but the naive fix could delete runtime-created data.

The missing concept was a preservation invariant:

```text
synchronize Git-managed files
without deleting runtime-created destination data
```

### Skills #1808

IssueTrace correctly traced public GitHub shorthand through ambient `GH_HOST`, but its proposed strategy did not fully preserve:

```text
public github.com behavior
GitHub Enterprise behavior
generic Git behavior
locked skill identity
```

The root cause was strong; the system-level constraints were incomplete.

## Grounding rule

Constraint analysis was intentionally tightened so it could not casually attribute behavior to unread files.

The prompt explicitly receives:

```text
Inspected files:
{state["inspected_files"]}
```

and applies the rule:

```text
Do not attribute a class, function, or behavior to a file unless
that file is listed in Inspected files and the supporting evidence
names that location.
```

Raw investigation history was removed from this prompt to reduce both token pressure and attribution drift.

## Result

Constraint discovery now produces a dedicated reasoning layer between root-cause analysis and implementation strategy.

```text
Root Cause
   ↓
Constraint / Invariant Analysis
   ↓
Strategy Evaluation
```

Milestone 1 was considered complete once the graph could preserve confirmed constraints, explicitly mark risky assumptions, and request more evidence without turning those assumptions into implementation facts.

---

# Milestone 2 — Fix Strategy Evaluation

## Goal

Prevent the first plausible implementation idea from becoming the fix plan.

V1 often knew **what failed** before it knew **which production strategy was safest**.

## Structured output

`FixStrategyEvaluation` records:

```text
candidate_strategies
rejected_strategies
selected_strategy
selection_reason
unresolved_strategy_risks
confidence
```

Matching fields were added to graph state.

## New flow

```text
Root Cause
→ Constraint Analysis
→ Fix Strategy Evaluation
→ Fix Planner
```

The evaluator receives the current constraints and must compare alternatives instead of immediately committing to one.

## Design intent

The evaluator is expected to answer questions such as:

- Which strategy best preserves confirmed invariants?
- Which strategy requires unsupported assumptions?
- Which option expands scope beyond the evidence?
- Which strategy should be rejected even if it appears locally correct?
- What unresolved risks remain after selection?

## Cross-model evaluation

A Gemini run was used as a cross-model check during development. It selected a different implementation strategy in one benchmark.

This was informative, but provider tuning was deliberately not turned into the goal of Milestone 2. The architecture needed to expose and record strategy comparison; it did not need to force every provider into the same answer.

## Result

The graph now distinguishes:

```text
understanding the failure
≠
selecting the implementation strategy
```

That distinction became the input to the hardened planner in Milestone 3.

---

# Milestone 3 — Hardened Fix Planner

## Goal

Prevent a plausible strategy from becoming speculative implementation detail.

Milestones 1 and 2 made reasoning richer, but the final plan still needed an explicit adversarial check before human review.

## New model

`FixPlanAudit` records:

```text
unsupported_modification_files
unsupported_implementation_details
scope_expansion_issues
violated_constraints
missing_risks_or_questions
confidence_mismatch
approved
revision_instructions
needs_more_investigation
investigation_requests
```

State also tracks bounded audit loops:

```text
fix_plan_investigation_round
max_fix_plan_investigations
fix_plan_revision_round
max_fix_plan_revisions
```

The working limits are two audit investigations and two revisions.

## Architecture

```text
Constraint Analysis
→ Strategy Evaluation
→ Draft Fix Plan
→ Fix Plan Audit
   ├─ approved
   │    ↓
   │ Human Review
   │
   ├─ needs more evidence
   │    ↓
   │ bounded repository investigation
   │    ↓
   │ constraints / strategy / plan again
   │
   ├─ plan problem
   │    ↓
   │ bounded plan revision
   │
   └─ budgets exhausted
        ↓
      Human Review
```

Budget exhaustion does **not** auto-approve the plan.

## Router

The core audit router became:

```python
def route_after_fix_plan_audit(state):
    if state["fix_plan_approved"]:
        return "approved"

    if (
        state["fix_plan_needs_more_investigation"]
        and state["fix_plan_investigation_round"]
        < state["max_fix_plan_investigations"]
    ):
        return "investigate"

    if (
        state["fix_plan_revision_round"]
        < state["max_fix_plan_revisions"]
    ):
        return "revise"

    return "budget_exhausted"
```

## Important engineering distinction

A plan revision cannot manufacture missing evidence.

If the audit says the plan lacks evidence, the graph routes back into repository investigation rather than asking the planner to rewrite unsupported details more convincingly.

## Token / runtime debugging

### Completion overflow

A `LengthFinishReasonError` occurred with a 4096-token completion cap during a large structured call.

The model cap was raised to:

```text
8192
```

Later prompts were also compacted rather than continually raising limits.

### Planner prompt growth

A later run approached roughly 31.5K prompt tokens because investigation history accumulated large repository observations.

The planner was compacted to the most recent four observations:

```python
recent_history = state["investigation_history"][-4:]
```

and individual observations are truncated for planning when excessively large.

This was a prompt-budget fix, not a reduction in evidence stored in state.

## Retrieval / planner hardening discovered during M3/M4 work

Several reusable safeguards were added while testing the planner.

### Failed reads no longer crash the graph

A historical `read_file` failure is captured as an observation.

```text
failed_read_targets
```

prevents repeatedly retrying the same failed path.

A failed read is not appended to `inspected_files`.

### Duplicate exact search protection

If the planner proposes the same exact repository search twice, one retry asks it to select a different action.

### Search → read progression

Historical MCP search returns:

```python
{
    "result": [
        "path/to/file.py\nsnippet...",
        ...
    ]
}
```

The first line is parsed into structured candidate paths.

State tracks:

```text
last_search_candidate_files
```

When a search has produced usable uninspected candidates and the planner immediately proposes another search, the planner gets one constrained retry asking it to read a relevant candidate instead.

The system deliberately does **not** force candidate index `0`; ranking may return an import/reference before the definition.

## Typer #1787 validation

The hardened planner eventually reached the exact defect:

```python
def value_from_envvar(...):
    rv = self.resolve_envvar_value(ctx)

    if rv is None:
        return None

    # missing:
    return rv
```

The approved plan became:

```text
files_to_modify:
  - typer/core.py

candidate_files_to_modify:
  []
```

with the exact intended change:

```text
return the resolved non-None envvar value
```

The final audit reported no unsupported files, unsupported details, scope expansion, or constraint violation.

## Key invariant established after M3

> Human approval of the M3 plan is not permission to patch candidate files.

Only confirmed `files_to_modify` become patch targets.

Milestone 3 was complete once the plan could survive an evidence-aware audit and route safely through bounded revision/investigation.

---

# Milestone 4 — Patch Generation

## Goal

Generate a concrete code-change proposal without allowing the model to write arbitrary repository files.

The original M4 boundary was:

```text
approved fix plan
→ one-file patch proposal
→ patch validation
→ END
```

No patch was applied to a repository at this stage.

## Initial patch proposal model

The first model returned:

```text
target_file
change_summary
patch
evidence_basis
risks
confidence
```

The patch target had to be exactly one confirmed `files_to_modify` entry.

## Semantic validation

`PatchValidation` records:

```text
target_allowed
unified_diff_valid
matches_fix_plan
preserves_constraints
unsupported_changes
scope_violations
validation_issues
approved
```

Approval requires both semantic validation and deterministic structural validation.

## First successful-looking Typer result

The initial Typer #1787 patch proposal was semantically exact:

```diff
--- a/typer/core.py
+++ b/typer/core.py
@@
-        if rv is None:
-            return None
+        if rv is None:
+            return None
+        return rv
```

M4 originally marked it:

```text
patch_validation_approved: True
patch_target_allowed: True
patch_unified_diff_valid: True
patch_matches_fix_plan: True
patch_preserves_constraints: True
```

## Runtime discovery: the patch was not a real unified diff

Milestone 5 later attempted to apply the stored patch with `git apply --check`.

Git rejected it:

```text
error: No valid patches in input
```

The reason was the hunk header:

```diff
@@
```

A real unified diff needs explicit ranges such as:

```diff
@@ -120,2 +120,3 @@
```

The first structural validator had only checked:

```python
if "@@" not in patch:
    ...
```

A bare `@@` therefore passed.

## Structural validator hardening

`validate_patch_structure()` was strengthened to require a real hunk-header pattern.

It also checks exact file-header lines instead of substring presence.

The stale Typer checkpoint was then correctly rejected as:

```text
Patch contains invalid unified-diff hunk header: '@@'
```

## Second runtime discovery: valid header, malformed hunk body

The patch-generation prompt was tightened to require explicit hunk ranges.

The LLM then produced:

```diff
@@ -120,5 +120,6 @@
         rv = self.resolve_envvar_value(ctx)

         # ...
```

The visible blank context line was actually an unprefixed empty string.

Inside a unified-diff hunk, unchanged blank lines still require a single-space context prefix.

`git apply` reported:

```text
error: corrupt patch at line 5
```

The validator was strengthened again to verify:

- context lines start with `" "`,
- removals start with `"-"`,
- additions start with `"+"`,
- `\ No newline at end of file` is accepted,
- hunk old/new counts match the header.

It correctly reported malformed hunk lines and line-count mismatches.

## Architectural change: stop asking the LLM to serialize diffs

The repeated failures demonstrated a better boundary:

```text
semantic edit generation
≠
diff serialization
```

The patch model was changed to return:

```text
target_file
change_summary
original_snippet
replacement_snippet
evidence_basis
risks
confidence
```

The LLM now proposes an exact source replacement rather than raw diff syntax.

## Exact source verification

Before a patch is constructed:

1. the exact historical snapshot is loaded,
2. the confirmed target file must exist,
3. `original_snippet` must match the target content,
4. it must occur exactly once,
5. the replacement is applied exactly once in memory.

If the snippet is missing or ambiguous, patch generation fails instead of guessing.

## Deterministic unified-diff generation

`patch_utils.py` introduces:

```python
build_unified_diff(
    original_content,
    modified_content,
    target_file,
)
```

using Python `difflib`.

An initial serializer bug concatenated diff headers because it combined:

```text
splitlines(keepends=True)
lineterm=""
"".join(...)
```

and produced:

```text
--- a/typer/core.py+++ b/typer/core.py@@ ...
```

The serializer was corrected to use:

```text
splitlines()
"\n".join(...)
```

with a final newline.

## Final Typer patch

The hardened M4 architecture generated:

```diff
--- a/typer/core.py
+++ b/typer/core.py
@@ -672,6 +672,7 @@
         # Absent environment variable or an empty string is interpreted as unset.
         if rv is None:
             return None
+        return rv

     def resolve_envvar_value(self, ctx: _click.Context) -> str | None:
```

Structural validation returned:

```text
issues: []
```

## M4 final architecture

```text
Approved fix plan
        ↓
LLM source-replacement proposal
        ↓
target-file equality check
        ↓
exact historical source lookup
        ↓
original snippet must match exactly once
        ↓
deterministic modified content
        ↓
deterministic unified diff
        ↓
semantic patch validation
        ↓
deterministic structural validation
```

Milestone 4 was complete once patch semantics remained model-driven while syntax and source matching became deterministic.

---

# Milestone 5 — Controlled Test Execution

## Goal

Validate an already-approved patch proposal without:

- modifying the original historical snapshot,
- running arbitrary LLM-generated shell commands,
- installing random dependencies,
- granting network/secrets by default,
- performing regression analysis yet.

The intended flow is:

```text
validated patch
→ grounded test selection
→ isolated exact-ref workspace
→ patch application
→ controlled test execution
→ captured runtime evidence
```

## State additions

Controlled test planning:

```text
test_targets
test_reason
test_selection_confidence
```

Isolated workspace:

```text
test_workspace_path
test_workspace_status
test_patch_applied
```

Controlled execution:

```text
test_command
test_exit_code
test_stdout
test_stderr
test_passed
test_timed_out
test_execution_status
```

These fields represent the current execution attempt and therefore replace older values rather than accumulating with reducers.

## Test planning model

`TestExecutionPlan` returns:

```text
test_targets
reason
confidence
```

The field descriptions explicitly forbid shell commands, flags, pipes, redirects, and arbitrary command strings.

The model chooses **what** should be tested, not **how** to execute it.

## Typer #1787 test-plan result

For the Typer envvar fix, the planner returned:

```text
test_targets: []
confidence: low
```

The repository contained envvar tests for arguments, but no existing grounded test specifically exercised `typer.Option(envvar=...)`.

Inventing a new test target would violate the evidence boundary.

This became an intentional safe outcome:

```text
skipped_no_test_targets
```

A missing test is not treated as a passing test.

## Test-preparation state

`prepare_test_execution()` distinguishes:

```text
no runnable grounded test
```

from:

```text
test ran and failed
```

No-target state:

```text
test_command: []
test_exit_code: -1
test_passed: False
test_timed_out: False
test_execution_status: skipped_no_test_targets
```

## Exact-ref workspace design

The V1 historical snapshot cache contains only searchable text/source extensions, which is correct for retrieval but insufficient for test execution.

Tests may require fixtures, package metadata, non-searchable project files, assets, lock/config files, and other repository content.

V2 therefore reuses the **same exact codeload archive**, not the filtered searchable snapshot.

New archive cache:

```text
(repo_url, ref) → raw ZIP bytes
```

The same exact ref feeds both:

```text
searchable historical snapshot
and
full isolated test workspace
```

This preserves:

```text
investigated ref
=
patched ref
=
tested ref
```

## Full workspace materialization

`materialize_repository_workspace()`:

1. retrieves the exact-ref codeload ZIP,
2. creates a fresh temporary directory,
3. extracts the full archive,
4. verifies one repository root,
5. returns the isolated repository path.

The original retrieval snapshot is never modified.

## Applying the patch

`test_runner.py` introduced:

```text
apply_patch_to_workspace()
```

The fixed command is controlled by IssueTrace:

```text
git apply --no-index --check -
git apply --no-index -
```

with:

```text
shell=False
cwd=<isolated workspace>
```

The patch is first checked, then applied.

## Runtime debugging: Windows stdin translation

A structurally valid deterministic patch initially failed against the exact source:

```text
patch does not apply
```

The source snapshot was verified as LF-only.

The remaining difference was the subprocess input path:

```python
input=patch
text=True
```

On Windows, text-mode stdin could translate line endings before Git received the patch.

The runner was changed to pass raw UTF-8 bytes:

```python
input=patch.encode("utf-8")
```

without `text=True`.

After that:

```text
git apply --check
→ success

git apply
→ success
```

against the isolated exact historical Typer workspace.

## Defense in depth for stale checkpoints

The Typer checkpoint had been created before structural validation was hardened and still claimed:

```text
patch_validated
```

even though its stored diff contained a bare `@@`.

`prepare_test_workspace()` therefore re-runs deterministic structural validation before materializing/applying a patch.

A stale checkpoint now safely produces:

```text
test_workspace_status: skipped_invalid_patch_structure
test_patch_applied: False
```

rather than reaching Git.

The validation chain is therefore:

```text
M4 semantic validation
→ M4 deterministic structural validation
→ checkpoint
→ M5 structural re-validation
→ git apply --check
→ isolated apply
```

## Controlled pytest command construction

The executor currently supports pytest-style Python targets.

A model-selected target may look like:

```text
tests/test_envvar.py::test_option_envvar
```

IssueTrace constructs:

```text
<current Python executable>
-m
pytest
<validated target>
```

The LLM does not choose the executable, module, shell, timeout, cwd, or environment.

## Target validation

`build_pytest_command()` requires:

- at least one target,
- no leading/trailing whitespace,
- no spaces/tabs/newlines in the target,
- no `|`, `&`, `;`, `>`, or `<`,
- a `.py` file component,
- no absolute path,
- resolved path must remain inside the workspace,
- referenced test file must actually exist.

This prevents inputs such as:

```text
../../outside.py
--collect-only
tests/test_x.py && whoami
```

from becoming executable command input.

## Controlled runner

`run_pytest_targets()` executes with:

```text
shell=False
cwd=<isolated workspace>
timeout=<bounded>
```

and returns:

```text
command
exit_code
stdout
stderr
passed
timed_out
```

No dependency installation occurs.

## Missing dependency behavior

The first positive smoke test failed because the development environment did not yet contain pytest:

```text
No module named pytest
```

This was considered correct runner behavior.

The runner did not install anything.

Pytest was then added manually to the development environment to validate the execution mechanism itself.

## Smoke-test validation

### Passing test

```text
exit_code: 0
passed: True
timed_out: False
```

### Failing test

```text
exit_code: 1
passed: False
timed_out: False
```

Pytest assertion evidence was captured in `stdout`.

### Timeout

A test deliberately sleeping beyond a one-second timeout produced:

```text
exit_code: -1
passed: False
timed_out: True
```

Partial pytest output was still captured.

## Node-level validation

`execute_controlled_tests()` was separately tested with a synthetic ready workspace.

It correctly mapped the runner result to graph state:

```text
test_exit_code: 0
test_passed: True
test_timed_out: False
test_execution_status: passed
status: tests_executed
```

## Graph routing

The M5 graph does not create a workspace if there is nothing grounded to run.

```text
validate_patch_proposal
→ plan_tests
→ prepare_test_execution
   ├─ no targets → END
   └─ ready
        ↓
prepare_test_workspace
   ├─ failure / invalid patch → END
   └─ ready + patch applied
        ↓
execute_controlled_tests
        ↓
       END
```

Routers:

```text
route_after_test_preparation
route_after_test_workspace
```

Typer #1787 produced:

```text
test_targets: []
test_execution_status: skipped_no_test_targets
route_after_test_preparation: end
```

The real graph therefore avoids downloading/extracting a workspace when test execution is already known to be impossible.

## M5 final safety properties

Milestone 5 ends with these guarantees:

1. the model cannot emit an arbitrary shell command,
2. only grounded existing test targets are selected,
3. no-target is a safe skip, not a pass,
4. runtime validation happens at the exact investigated ref,
5. the original repository snapshot remains unchanged,
6. a stale checkpoint cannot bypass current structural validation,
7. patch application is preflighted with `git apply --check`,
8. test paths cannot escape the temporary workspace,
9. execution is bounded by a timeout,
10. stdout/stderr/exit code are preserved as evidence,
11. project dependencies are not installed automatically,
12. passing, failing, timeout, and skipped outcomes remain distinguishable.

Milestone 5 is complete.

---

# Milestone 6 — Patch Evaluation + Regression Analysis

## Status

**Complete.**

## Goal

Interpret raw patch/test execution evidence without collapsing `test passed` into `patch is production-safe`.

Patch evaluation considers the proposed change, test coverage, execution result, unresolved risks, likely regressions, and whether the available runtime evidence is actually meaningful.

## Result

```text
validated patch
→ controlled test evidence
→ patch / regression evaluation
→ human patch review
```

A skipped test, missing dependency, timeout, or narrowly targeted passing test remains distinguishable from strong regression evidence.

---

# Milestone 7 — Human Review of Patch/Test Evidence

## Status

**Complete.**

## Goal

Give the human reviewer a second decision point after patch generation and runtime evidence.

The review receives the validated patch, test-selection rationale, execution outcome, regression analysis, and unresolved risks.

## Result

The second human-review branch was integrated and validated end-to-end on the Typer benchmark.

```text
human approval of fix plan
≠
human approval of patch/test evidence
```

This prevents an earlier planning approval from becoming blanket authorization for later repository actions.

---

# Milestone 8 — Planner + Investigation Budget Improvements

## Status

**Complete.**

## Goal

Improve bounded investigation efficiency without encoding benchmark-specific behavior.

M8 focused on planner/retrieval handoff, audit-investigation routing, budget semantics, and avoiding repeated discovery work.

## Audit-investigation routing

Fix-plan audits can request additional repository evidence. Those requests now activate explicit audit-investigation state:

```text
audit_investigation_active
```

`prepare_audit_investigation()` extends both tool-action and successful-read budgets by a small bounded amount.

During an active audit investigation, root-cause sufficiency does not immediately terminate the loop. The graph continues until the audit evidence budget is consumed or the audit objective is otherwise resolved.

Normal investigation semantics remain unchanged: outside audit mode, sufficient evidence still wins before budget exhaustion.

## Audit context

Machine-generated audit requests are treated as an explicit investigation objective instead of being inferred from generic reviewer feedback.

During audit investigation the planner is told:

```text
goal != prove the root cause again
goal == gather the additional evidence requested by the fix-plan audit
```

This reduced drift back into already-established root-cause questions.

## Search → read progression

The planner retains search-result candidates in `last_search_candidate_files`.

After a repository search, the graph prefers consuming a useful candidate before performing unnecessary rediscovery. It deliberately does **not** force candidate index `0`: ranking is useful but not infallible.

The planner chooses among valid ranked candidates using the current evidence gap and the previous search target. The previous search query is included so an exact symbol search such as `class TyperOption` can favor a definition/implementation file over an import-only or parser reference.

## Exact-path and duplicate safeguards

M8 preserves deterministic validation around planner output:

- exact uninspected paths named in evidence/audit requests are preferred,
- already-inspected files are not reread,
- failed read targets are not retried,
- exact duplicate repository searches are blocked,
- invalid or invented read targets cannot escape final validation.

## Query normalization

Repository search normalization was added for common class/member targets so model-generated member syntax can still discover the defining class when appropriate.

Example:

```text
TyperOption.value_from_envvar
→ class TyperOption
```

The goal is discovery, not pretending a class-level hit is method-level evidence.

## Historical search ranking

Historical repository search was hardened so source-file preference is only applied **after** a real query match.

```text
query match required
→ definition / source / test / docs weighting
→ ranked snippets
```

Definition lines receive additional weight.

## GitHub and MCP runtime hardening

GitHub tree/file requests now consistently use authenticated headers when a token is configured, restoring normal authenticated rate limits during investigation.

MCP stdio diagnostics were also corrected so debug/rate-limit messages go to `stderr`; `stdout` remains reserved for JSON-RPC traffic.

## Model routing used during M8

```text
triage_issue      → Groq Qwen 3.8 27B
audit_fix_plan    → Groq GPT-OSS-120B
other heavy nodes → Cerebras GPT-OSS-120B
```

Groq structured output for the fix-plan audit uses strict JSON Schema mode.

## Typer validation

The M8 validation runs exposed both successful behavior and an important limit.

The agent eventually read `typer/core.py` and established the concrete defect:

```python
def value_from_envvar(...):
    rv = self.resolve_envvar_value(ctx)

    if rv is None:
        return None

    # missing:
    return rv
```

Once that file was inspected, the root-cause hypothesis became high confidence and the selected strategy converged to the narrow one-line fix.

The audit investigation also continued correctly after root-cause `enough_evidence=True`, proving that audit-specific evidence gathering was no longer prematurely terminated.

## M8 stopping point

Further tuning began to show diminishing returns.

The remaining failure mode was not primarily planner routing: the fix-plan auditor repeatedly demanded runtime/test proof even after inspected source established a complete call chain and concrete defect.

Continuing to add Typer-specific planner rules would risk over-engineering and benchmark overfitting.

M8 therefore closes with this boundary:

> Planner behavior should reliably reach a sufficiently grounded answer through different reasonable paths; it does not need to reproduce one exact benchmark path.

The repeated demand for redundant runtime confirmation is carried into M9 as an evidence-calibration problem.

---

# Milestone 9 — Evidence Sufficiency Calibration

## Status

**Complete — stabilization candidate.**

## Goal

Calibrate how IssueTrace converts evidence quality into:

```text
enough_evidence
confidence
fix-plan confidence
strategy confidence
patch confidence
test confidence
```

The objective is not maximal confidence.

The objective is well-calibrated confidence that preserves V1's strongest behavior:

> when evidence is insufficient, stay inconclusive instead of inventing certainty.

The first concrete calibration target comes directly from M8:

> If inspected source establishes a complete causal chain from symptom → execution path → concrete defect, and no contradictory evidence exists, runtime/test evidence should be optional corroboration rather than a mandatory prerequisite for fix-plan approval.

M9 began as evidence-sufficiency calibration, but the integrated benchmark runs expanded it into the final stabilization milestone for the complete patch/test/human-review workflow.

The goal remained deliberately narrower than building a production autonomous coding agent:

```text
investigate before proposing a fix
→ distinguish discovery from inspected evidence
→ stop rather than invent missing implementation details
→ generate and validate a bounded patch
→ run only controlled tests in an isolated historical workspace
→ preserve meaningful human approval boundaries
```

The main engineering rule that emerged during M9 was:

> Fix deterministic workflow defects in code. Do not answer every stochastic model miss with another field, node, agent, or loop.

## Initial Skills #1808 calibration target

The main early M9 benchmark was:

```text
repository: vercel-labs/skills
issue: #1808
ref: 65658a84d05961bbd0e2ea1afedb976946131315
```

The investigation efficiently established the important failure chain:

```text
skills update
→ buildUpdateInstallSource / buildLocalUpdateSource
→ shorthand GitHub source passed to skills add
→ shorthand parsed again using current GH_HOST
→ public github.com lock entry can resolve against GitHub Enterprise
```

One narrow strategy investigated during this phase was to prefer the stored fully-qualified `entry.sourceUrl || entry.source` in the `skillPath` path while preserving:

- normal/new-install `GH_HOST` behavior,
- GitHub Enterprise compatibility,
- refs and subpaths,
- locked skill identity,
- non-GitHub source handling.

The benchmark was useful because a locally plausible URL change was not enough. The plan also had to preserve the identity and compatibility semantics recorded in the lock entry.

## Gemma model experiments and bounded root-cause output

Cerebras Gemma 4 31B was strategically stronger than GPT-OSS on the Skills benchmark, but early structured-output calls showed pathological completion behavior. Calls reached exact 8k, 12k, and even 20k completion ceilings with `reasoning_tokens=0`.

The root-cause stage was tightened by:

- making the `analyze_root_cause()` prompt concise and direct,
- bounding `RootCauseHypothesis` list lengths,
- limiting the hypothesis to two concise sentences,
- binding the root-cause node to approximately 3072 maximum completion tokens.

This made the normal root-cause output shorter and more stable. In successful Skills runs, one direct read of `src/update-source.ts` was enough to establish the core mechanism.

The global Cerebras configuration used during this period was approximately:

```python
ChatOpenAI(
    model="gemma-4-31b",
    api_key=os.getenv("CEREBRAS_API_KEY"),
    base_url="https://api.cerebras.ai/v1",
    temperature=0.2,
    max_completion_tokens=12860,
)
```

Specific nodes retained lower per-node completion limits where appropriate.

Google-hosted Gemma also reasoned well, but the available paid tier's 16k input TPM limit repeatedly caused rate-limit failures during the heavy workflow. Cerebras therefore remained the practical provider for full runs.

## Request-level audit investigation

The fix-plan auditor could emit a material request such as:

```text
Inspect appendFolderAndRef and verify that a full URL with a subpath/ref
is handled without being reinterpreted through GH_HOST.
```

Before M9, the planner could wander into unrelated tests or files instead of answering that exact request.

M9 added request-level audit state:

```text
active_audit_request: str
resolved_audit_requests: list[str]
resolved_audit_evidence: list[str]
audit_investigation_active: bool
```

These are current state values, not additive reducer fields.

`prepare_audit_investigation()` now selects the first unresolved request and activates focused investigation. `plan_investigation()` receives only that current objective instead of trying to solve every audit request simultaneously.

`extract_audit_symbols()` recognizes both backticked and single-quoted identifiers. An audit-symbol search may deliberately lead back to a previously inspected file when the new request asks a different question about code in that file.

## Semantic audit-request resolution

A successful `read_file` does not automatically resolve an audit request.

M9 introduced `AuditRequestAssessment` and a separate structured audit-request assessment inside `assess_evidence()`:

```text
request_resolved: bool
reason: str
```

After a successful read, the model decides only whether the current request was directly answered by the inspected content.

This was validated in a Skills run:

```text
search_repository('appendFolderAndRef')
→ read_file('src/update-source.ts')
→ Audit request resolved: True
```

The resolution correctly noted that `appendFolderAndRef` uses `supportsAppendedSubpath`, which explicitly handles HTTP/HTTPS GitHub/GitLab URLs.

Question text alone was not enough for downstream reasoning. Constraint analysis could later recreate the same resolved fact as a risky assumption. M9 therefore added `resolved_audit_evidence`, where each entry records both the request and the semantic resolution:

```text
Request: Inspect appendFolderAndRef...
Resolution: inspected src/update-source.ts shows that
supportsAppendedSubpath recognizes the relevant full URL forms...
```

Constraint analysis receives those resolution summaries and is instructed not to resurrect a directly resolved fact as missing evidence unless later inspected evidence contradicts it.

## Human feedback propagation

`reopen_investigation()` was corrected so that:

- an unresolved `active_audit_request` remains the focused objective,
- otherwise explicit human `investigate_more` feedback becomes the focused request,
- generic human investigation remains generic when neither exists.

This preserved the distinction between machine-requested audit evidence and new human feedback.

## Focused reread boundary

Focused rereads are sometimes necessary: the same file may need to be read again for a new reviewer question.

Allowing unlimited rereads created repeated loops, especially in the failing Typer investigation. M9 therefore bounded both exact-path and audit-symbol rereads without adding another state field:

```text
the file has been inspected exactly once
→ one focused reread is allowed

the file already appears twice in inspected_files
→ another focused reread is rejected
```

The existing `inspected_files` history is sufficient to enforce this boundary.

## Explicit completion when all audit requests are resolved

Request resolution previously updated state but could still leave routing dependent on generic root-cause sufficiency/budget logic.

M9 added:

```text
status: audit_investigation_resolved
```

when the final active audit request is resolved.

`route_after_assessment()` now returns:

```text
audit_resolved
```

and the graph routes through:

```text
finish_audit_investigation()
→ analyze_constraints
```

The terminal audit-investigation state records:

```text
investigation_complete: True
audit_investigation_active: False
stop_reason: audit_requests_resolved
status: audit_investigation_complete
```

This prevents the final resolved request from consuming another planner round merely because the generic evidence assessor has a different opinion.

## Duplicate exact snippet handling

Patch generation encountered a deterministic ambiguity in Skills. Gemma proposed a small exact `original_snippet` that appeared twice in `src/update-source.ts`.

Prompting the model to make the snippet unique produced oversized replacements and did not reliably solve the ambiguity. Falling back to:

```python
source.replace(snippet, replacement, 1)
```

would silently modify the first occurrence even when the second was intended.

M9 introduced `PatchOccurrenceChoice` and deterministic occurrence handling:

1. find every exact character position of `original_snippet`,
2. provide bounded surrounding source context for each identical occurrence,
3. ask a structured model for the intended zero-based occurrence,
4. validate the chosen index,
5. perform deterministic slice replacement at that exact position.

The Skills validation produced:

```text
Match count: 2
Selected occurrence: 1
Patch target: src/update-source.ts
Patch confidence: high
```

The resulting patch passed deterministic structure checks and semantic validation. Exact-source validation was not weakened.

## JavaScript/TypeScript controlled testing

The original test planner scanned only Python `.py` tests. Skills therefore produced no targets even though TypeScript tests existed.

Candidate discovery was expanded to recognize:

```text
.py
.ts
.tsx
.js
.jsx
.mjs
.cjs
```

and common test locations/patterns:

```text
/tests/
/test/
.test.
.spec.
```

The evidence rule remained unchanged:

> A filename can discover a candidate, but a target can be selected only when supplied source content demonstrates relevance.

The controlled runner was generalized to detect and execute:

- Python/pytest,
- JavaScript/Vitest,
- npm,
- pnpm,
- Bun,
- Corepack fallback,
- Windows executable variants such as `.cmd`.

It does not install missing dependencies.

## Safe termination for unresolved fix-plan evidence

Dockhand #1162 exposed a deterministic routing defect.

The fix-plan auditor could return:

```text
needs_more_investigation: True
```

but when the allowed audit-investigation rounds were exhausted, routing fell through to fix-plan revision. That encouraged IssueTrace to revise around missing Hawser source evidence and invent cross-repository implementation details.

M9 added:

```text
fix_plan_blocked: bool
fix_plan_block_reason: str
```

and the terminal node:

```text
finish_fix_plan_blocked()
```

Routing now follows:

```text
needs investigation + budget available
→ prepare_audit_investigation

needs investigation + budget exhausted
→ finish_fix_plan_blocked
→ END
```

The full audit branch is:

```text
audit_fix_plan
   ├─ approved → human_review
   ├─ investigate → prepare_audit_investigation
   ├─ revise → prepare_fix_plan_revision
   ├─ blocked → finish_fix_plan_blocked → END
   └─ revision budget exhausted → human_review
```

A zero-API routing test confirmed:

```text
Route: blocked
fix_plan_blocked: True
status: fix_plan_blocked
```

This is a deterministic safety improvement and remains part of M9.

## Invalid-patch termination before test planning

Typer #1787 exposed another graph defect. A patch could have:

```text
patch_validation_approved: False
```

while the graph still followed an unconditional edge to `plan_tests`.

M9 added:

```text
route_after_patch_validation()
finish_invalid_patch()
```

The branch is now:

```text
generate_patch_proposal
→ validate_patch_proposal
   ├─ valid → plan_tests
   └─ invalid → finish_invalid_patch → END
```

The invalid terminal state records:

```text
ready_for_human_patch_review: False
status: patch_validation_failed
```

This was validated in an actual Typer run and remains a required deterministic boundary.

## Patch grounding-repair experiment

One Typer patch proposal targeted `typer/core.py` but copied an `original_snippet` from the public `Option()` declaration in `typer/params.py`.

Exact-source validation correctly found:

```text
Match count: 0
```

M9 experimented with one narrowly scoped grounding-repair attempt containing only:

- the confirmed target file,
- exact historical target contents,
- the approved fix summary,
- recommended changes.

The repair prompt excluded broad investigation context to reduce cross-file contamination.

The experiment also relaxed the requirement that `original_snippet` occur exactly once, because duplicate occurrences already have a safe selector.

However, one repair returned:

```text
original_snippet: 'None'
Match count: 223
```

This forced the occurrence selector into a meaningless choice. The finding is documented, but the repair mechanism is not treated as a proven architectural success and should not be expanded casually.

## Fix-plan file-selection tightening

Typer also produced a more important planning error:

```text
root cause: TyperOption.value_from_envvar omits return rv
recommended change: modify TyperOption.value_from_envvar
files_to_modify: ['typer/params.py']
```

The correct implementation location was `typer/core.py`.

`generate_fix_plan()` was tightened so that:

- `files_to_modify` contains only files actually requiring code changes,
- inspection or call-path relevance alone does not make a file writable,
- public API definition alone does not make a file writable,
- unconfirmed locations remain in `candidate_files_to_modify`,
- multiple files remain allowed when inspected evidence supports changing each,
- every confirmed modification file should correspond to a recommended change.

Debug output was added for confirmed files, candidate files, and recommended changes.

Prompt tightening alone did not eliminate the stochastic Typer mis-selection.

## Root-cause provenance experiment

To associate a root-cause mechanism with the files that directly established it, M9 experimented with:

```text
root_cause_evidence_files: list[str]
```

The intended meaning was:

> inspected repository files whose contents directly support the current root-cause mechanism.

It was deliberately not defined as `files_to_modify` because evidence provenance and write targets are different concepts.

Returned paths were deterministically validated against:

```text
state["repo_files"]
state["inspected_files"]
```

### LangGraph state-schema omission

The first implementation added the field to the Pydantic output but omitted it from `IssueAgentState` and the initial state.

The root-cause node printed:

```text
Root-cause evidence files: ['typer/core.py']
```

but the fix planner later received an empty list because LangGraph discarded the undeclared state key.

Adding the field to both state definitions fixed that concrete persistence bug.

### Provenance accumulation

The first implementation then unioned provenance across hypothesis rounds:

```text
params.py
→ models.py
→ core.py
```

All three could remain marked even when the current hypothesis depended only on `core.py`.

The logic was changed so every root-cause call returned provenance for the current hypothesis rather than blindly accumulating historical values.

### Final stabilization decision

Fresh runs showed that the field still did not reliably correct model file selection and added schema, state, prompt, and debugging complexity. It had been introduced while chasing one stochastic Typer planning miss, not a general deterministic workflow failure.

The final M9 stabilization therefore removed `root_cause_evidence_files` from:

- `RootCauseHypothesis`,
- `IssueAgentState`,
- initial state,
- root-cause prompts and return values,
- fix-planning prompts.

The simpler architecture is easier to explain and retains the real safety rule: only inspected, plan-confirmed `files_to_modify` can become patch targets.

## Typer root-cause instability and hypothesis anchoring

Earlier Typer runs successfully established:

```text
TyperOption.value_from_envvar
→ rv = self.resolve_envvar_value(ctx)
→ rv is returned only when None
→ non-None rv falls through without return
→ add return rv
```

After several prompt/state changes, another run read `typer/core.py` but remained anchored to an earlier `OptionInfo → TyperOption` propagation hypothesis. It exhausted investigation/audit budgets and safely stopped at `fix_plan_blocked`.

This demonstrated two different outcomes:

```text
safety behavior: successful
root-cause reasoning: regressed
```

The same issue/ref can differ because model reasoning is generative, large file reads can hide a tiny defect, and prompts that strongly preserve a previous hypothesis can reinterpret decisive evidence through an earlier weak theory.

The root-cause prompt was therefore changed from:

```text
preserve the previous hypothesis unless new evidence contradicts it
```

to the more balanced rule:

```text
preserve the previous hypothesis only while it remains best-supported;
when new inspected evidence directly establishes a concrete defect that
explains the symptom, replace the earlier inferred mechanism;
the new evidence need not literally contradict the previous hypothesis.
```

No Typer-specific missing-return heuristic was added.

## Unified Gemma routing for stabilization

The final stabilization pass routed every graph-facing model call through the shared:

```python
model = gemma_model
```

This includes triage and fix-plan auditing, which previously used separate Groq/Gemini choices.

The Cerebras Gemma temperature was changed from `0.2` to:

```text
temperature=0
```

This does not make model reasoning fully deterministic, but it removes avoidable sampling variance and makes benchmark comparisons easier to interpret.

Alternate provider definitions remain available in `llm.py`; they are not used by current graph nodes.

## Controlled test-planning stabilization

The fresh Typer stabilization run exposed a deterministic context-overflow bug in `plan_tests()`.

The node included up to 6,000 characters from every repository test file. The request reached approximately 143k tokens against a 131k context limit.

The fix was intentionally small:

1. derive lexical relevance terms from the issue, root cause, fix, patch summary, and recommended tests,
2. rank test files by matches in their source content,
3. include at most 12 candidates,
4. include at most 5,000 characters from each candidate.

This bounds candidate evidence to approximately 60k characters before the rest of the prompt.

The model still chooses the target, but a deterministic allowlist now removes any selected target whose file source was not supplied in `test_candidate_contents`.

This enforces the existing principle:

> test filename discovery is not test relevance evidence.

## Dependency classification from nested test output

The resumed Typer run executed 32 focused tests:

```text
26 passed
6 failed
```

The six failures were wrapper tests that invoked:

```text
python -m coverage
```

inside a subprocess. The missing `coverage` message appeared inside pytest `stdout`, not top-level runner `stderr`, so the workflow initially classified the result as behavioral failure.

Dependency detection was updated to scan combined stdout/stderr for controlled infrastructure markers such as:

```text
No module named ...
node_modules missing
cannot find module ...
vitest: command not found
'vitest' is not recognized
```

No dependency installation was added.

## Benchmark selection and checkpoint resume

`main.py` now contains the three historical cases:

```text
typer
dockhand
skills
```

and accepts:

```text
--case
--thread-id
--resume
```

`--resume` remains false by default. A run can be started with a fresh explicit thread ID and, after an external/model/API crash, resumed from the next pending node with the same ID:

```bash
uv run python main.py --case skills --thread-id skills-run-01
uv run python main.py --case skills --thread-id skills-run-01 --resume
```

Completed nodes are not replayed.

## Deterministic regression tests

M9 added a focused pytest suite covering:

- invalid patch routing,
- blocked fix-plan routing,
- resolved audit routing,
- one-time focused rereads,
- duplicate snippet positions and deterministic selected-occurrence slicing,
- unified-diff structural validation,
- pytest path traversal rejection,
- Python and JavaScript/Vitest environment detection,
- relevance-ranked/bounded test evidence,
- dependency errors embedded in pytest stdout,
- test-target source-evidence allowlisting.

Pytest discovery is scoped to `tests/` so executable helper scripts are not accidentally collected.

Final result:

```text
13 passed
```

## Fresh stabilization benchmark runs

The final M9 changes were exercised with new thread IDs. Human checkpoints were treated as real safety controls rather than automatically approved transitions.

### Typer #1787

```text
repository: fastapi/typer
issue: #1787
ref: 959a356fec72cedcfd4ee3f84790789f8e961989
thread: stabilization-typer-20260830-01
final status: patch_approved
```

The run followed:

```text
typer/params.py
→ typer/models.py
→ typer/main.py
→ typer/core.py
```

After reading `typer/core.py`, Gemma correctly replaced the earlier propagation hypothesis with:

```text
TyperOption.value_from_envvar resolves rv but fails to return a non-None rv.
```

The fix planner selected:

```text
files_to_modify: ['typer/core.py']
recommended change: return self.resolve_envvar_value(ctx) result
```

Patch generation found one exact occurrence, produced a valid bounded patch, and passed deterministic and semantic validation.

The first `plan_tests` call crashed because of the unbounded candidate prompt described above. The same thread resumed with `--resume` after the bounded-evidence fix.

The resumed run selected focused environment-variable tests, created the historical workspace, applied the patch, detected pytest, and executed 32 tests. Twenty-six passed; six wrapper checks were blocked by missing `coverage` infrastructure. The human patch review approved the exact one-line fix with that limitation recorded.

This run demonstrates that the simplified root-cause architecture can still complete the full workflow.

### Dockhand #1162

```text
repository: Finsys/dockhand
issue: #1162
ref: v1.0.32
thread: stabilization-dockhand-20260830-01
final status: fix_plan_rejected
```

The run correctly identified:

```text
deployStack uses cpSync as an additive overlay
→ deleted repository files are not represented at the destination
```

It also inspected `scripts/emergency/export-stacks.sh` and established that `.env` data inside stack directories has preservation significance.

The focused audit loop resolved the first preservation request. A second request asked about Hawser deletion protocol behavior. Gemma then overclaimed that Dockhand caller code was sufficient to resolve Hawser behavior even though Hawser source was not available.

The resulting plan proposed a Dockhand-only destination cleanup with a `.env` whitelist. That plan was speculative and did not match the evidence boundary of the real cross-repository solution.

The human fix-plan checkpoint rejected it:

```text
Rejected: Dockhand source does not establish Hawser deletion semantics.
```

This run did not reach `fix_plan_blocked` because the semantic audit model incorrectly marked the request resolved. The deterministic blocked route still works when `needs_more_investigation=True`; the remaining problem is an audit false positive, not missing routing machinery.

No new agent/state/loop was added in response.

### Skills #1808

```text
repository: vercel-labs/skills
issue: #1808
ref: 65658a84d05961bbd0e2ea1afedb976946131315
thread: stabilization-skills-20260830-01
final status: fix_plan_rejected
```

The first triage call exhausted the full Gemma completion limit instead of producing its small structured result:

```text
completion_tokens: 12860
reasoning_tokens: 0
```

The prompt itself was small, so this was treated as a model-generation failure rather than a graph redesign opportunity. The same thread resumed successfully with `--resume`.

The investigation then established the correct mechanism through:

```text
src/github-host.ts
→ src/update.ts
→ src/update-source.ts
→ src/add.ts
→ src/source-parser.ts
→ src/git.ts
```

Gemma correctly concluded that update passes shorthand to add, `parseSource` expands shorthand using current `GH_HOST`, and `cloneRepo` uses the resulting URL without correcting the host.

The strategy stage nevertheless converged on a broader `sourceUrl` substitution. After human `investigate_more` feedback, it confirmed that the current `skillPath` branch exists for identity/subpath behavior but still proposed always using `sourceUrl` in both update-source builders.

That plan was rejected because it did not demonstrate preservation of:

- exact locked skill name,
- folder/subpath behavior,
- refs,
- GitHub Enterprise behavior.

This run is evidence of model/semantic-audit variance, not evidence that the core investigation mechanism is absent. An earlier Skills run completed the full patch-validation-test-review workflow successfully, including duplicate occurrence selection.

## Deterministic fixes that should remain

M9 distinguishes the following as general workflow improvements:

- search results remain discovery until files are read,
- investigation and audit loops remain bounded,
- active audit requests focus investigation,
- semantic request-resolution evidence is persisted,
- focused rereads are limited,
- resolved audit requests exit cleanly,
- reviewer feedback is propagated,
- structured schemas have bounded list sizes,
- fix strategies cannot be empty,
- exact duplicate snippets use occurrence selection and deterministic slicing,
- missing dependencies are never installed automatically,
- pytest/Vitest/pnpm/Bun/Windows execution is controlled,
- infrastructure failure is distinct from behavioral failure,
- invalid patches cannot proceed to testing,
- unresolved required evidence blocks instead of being revised around,
- test-planning prompts and selected targets are deterministically bounded/grounded,
- checkpoint thread IDs and resume behavior are explicit.

## Experiments or model-sensitive behavior not treated as architecture

The following are documented but should not automatically grow into more machinery:

- the patch grounding-repair retry,
- root-cause evidence provenance,
- one Typer run missing a tiny defect in a large file,
- one Dockhand audit call falsely resolving missing Hawser evidence,
- one Skills strategy selecting a compatibility-risky alternative,
- one Gemma structured call consuming its full completion budget.

These are valuable benchmark observations. They are not all deterministic workflow defects.

## Known remaining limitations

1. **Audit false positives remain possible.** A semantic model can claim that a request is resolved when the inspected file only shows a caller or protocol payload, not the requested external implementation.
2. **Human review is still required.** The Dockhand and Skills stabilization runs were stopped correctly only because the human checkpoint rejected unsupported plans.
3. **Blocked-plan UX is terminal.** `finish_fix_plan_blocked → END` intentionally prevents approval of a plan with known missing evidence. A future restricted review could allow only reject/investigate-more, but it is not implemented.
4. **Structured content can still be malformed.** Some constraint runs produced placeholder-like or punctuation-corrupted list items. This is documented rather than answered with another schema layer during stabilization.
5. **Temperature zero is not deterministic reasoning.** Provider execution and generative decisions can still differ across identical runs.
6. **Dependency-limited tests do not establish merge safety.** The evaluator distinguishes safe-to-review from fully behaviorally validated.

## M9 completion boundary

M9 is considered complete because the project now demonstrates the intended learning/resume-project scope:

```text
issue investigation
→ evidence-grounded root cause
→ constraints and strategy comparison
→ audited human-approved fix plan
→ bounded patch generation
→ deterministic patch validation
→ isolated controlled testing
→ regression/test-evidence evaluation
→ final human patch review
```

The goal is not perfect benchmark reliability. The goal is a technically credible, explainable system with explicit evidence and safety boundaries.

M10 remains optional and paused while V2 is documented and packaged.

---

# Milestone 10 — Optional Branch / PR Workflow

## Status

Planned, optional, and currently paused.

## Goal

Only after patch/test evidence and human review are mature, optionally add repository write operations such as:

```text
create branch
apply approved patch
commit
push
open pull request
```

This milestone must preserve explicit human authorization and should not turn the agent into an unrestricted shell or Git operator.

Branch / PR capabilities are intentionally last because every earlier milestone exists to improve the quality and safety of the artifact that would eventually be written.

---

# V2 Benchmark Carry-Forward

The V1 historical benchmark remains useful as a regression suite, but V2 should not overfit to it.

## Typer #1787

V2 demonstrated:

- exact root cause,
- confirmed `typer/core.py` patch target,
- exact missing-return fix,
- hardened plan audit,
- exact source-replacement patch generation,
- deterministic unified diff,
- isolated exact-ref patch application,
- isolated controlled test execution,
- infrastructure-aware result classification,
- final human patch approval in the fresh M9 stabilization run.

## Dockhand #1162

The important V2 concern remains preservation:

```text
fix stale Git-managed files
without deleting runtime-created destination data
```

This case is valuable for constraint, cross-repository evidence boundaries, and strategy evaluation. The fresh M9 stabilization run found the correct Dockhand mechanism but the semantic auditor overclaimed unavailable Hawser evidence; the human checkpoint rejected the plan.

## Skills #1808

The important V2 concern remains compatibility:

```text
public GitHub
GitHub Enterprise
generic Git
locked skill identity
```

This case is valuable for strategy and invariant reasoning. An earlier M9 run completed the full patch/test/review workflow; the later stabilization run found the failure mechanism but its broader `sourceUrl` plan was rejected because locked identity/ref/subpath compatibility was not established.

The benchmark should be used to expose general architectural failures, not to encode special-case rules.

---

# Main Engineering Lessons from V2 M1–M9

1. **Correct root cause does not imply correct production strategy.** Constraints and strategy selection deserve their own graph stages.
2. **Plan auditing must distinguish missing evidence from weak wording.** Missing evidence routes back to repository investigation.
3. **Human plan approval is not a wildcard write permission.** Candidate files remain non-writable.
4. **The LLM should propose semantics, not serialize deterministic formats.** Exact snippet replacement is a better model boundary than raw unified-diff generation.
5. **Patch syntax needs real validation.** A string containing `@@` is not necessarily a valid unified diff.
6. **Runtime tools expose validation bugs that prompt-only testing misses.** `git apply --check` found malformed patches that semantic validation accepted.
7. **Exact historical correctness must extend into test execution.** Investigated, patched, and tested refs must be identical.
8. **The retrieval snapshot and execution workspace have different needs.** Search can use filtered source files; testing needs the full archive.
9. **A missing test is not a passing test.** Safe skip is an explicit outcome.
10. **The model should never control the shell.** Logical test selection and command construction are separate responsibilities.
11. **Dependency installation is a policy decision, not a hidden convenience.** M5 captures missing dependencies instead of installing them.
12. **Execution evidence and regression judgment are different layers.** M5 captures facts; M6 interprets them.
13. **A deterministic routing or validation defect deserves a code fix; one weak model generation may not.** Benchmark variance should not automatically expand architecture.
14. **Semantic audit is useful but fallible.** Human review remains necessary when the auditor overclaims what an inspected file proves.
15. **Prompt inputs and structured outputs need deterministic boundaries.** M9 bounds test evidence, rereads, schemas, and selectable targets.
16. **Simpler state is preferable when an experimental field does not improve behavior.** Root-cause provenance was removed after evaluation rather than retained by default.

---

# Current V2 State

Completed:

```text
V2 M1 — Constraint / Invariant Discovery
V2 M2 — Fix Strategy Evaluation
V2 M3 — Hardened Fix Planner
V2 M4 — Patch Generation
V2 M5 — Controlled Test Execution
V2 M6 — Patch Evaluation + Regression Analysis
V2 M7 — Human Review of Patch/Test Evidence
V2 M8 — Planner + Investigation Budget Improvements
V2 M9 — Evidence Sufficiency Calibration + Workflow Stabilization
```

Current focus:

```text
V2 documentation, benchmark reporting, demo, and resume/interview packaging
```

Optional later milestone:

```text
V2 M10 — Optional Branch / PR Workflow
```

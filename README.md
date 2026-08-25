# IssueTrace

IssueTrace is a LangGraph-based multi-agent system for investigating open-source GitHub issues and producing evidence-grounded fix plans.

It is designed to behave less like a chatbot and more like a software-engineering investigation workflow: understand the issue, inspect the repository, gather evidence, adapt the investigation, form and challenge root-cause hypotheses, and produce a fix plan for human review.

> **Status: V1 complete + MCP integration complete + V2 Milestones 1–5 complete.** IssueTrace now strengthens fix plans with constraint discovery and strategy evaluation, generates evidence-grounded patch proposals, materializes exact historical repository snapshots into isolated workspaces, applies validated patches there, and can execute grounded pytest targets through a controlled runner. V2 Milestone 6 (patch evaluation + regression analysis) is next.

---

## Why IssueTrace?

A GitHub issue rarely contains enough information to safely propose a fix.

A developer often needs to:

- inspect multiple files,
- trace an execution path,
- understand repository structure,
- compare expected and actual behavior,
- inspect tests,
- revise a hypothesis as new evidence appears,
- distinguish direct evidence from inference,
- stop when the available evidence is still insufficient.

IssueTrace is built around that loop.

```text
Issue
  ↓
Issue Triage
  ↓
Investigation Planner
  ↓
Repository Tool
  ↓
Observation / Evidence
  ↓
Root-Cause Analysis
  ↓
Enough Evidence?
  ├── No  → Plan next investigation step
  └── Yes → Fix Plan
                ↓
           Human Review
```

The agentic behavior is not a single long prompt. It is the repeated cycle:

```text
observe → decide what evidence is missing → use a tool → inspect result
→ update hypothesis → reassess evidence → continue or stop
```

---

## V1 Scope

V1 starts with a public GitHub repository and an issue supplied by the user.

```text
Repository URL + Issue Number
            ↓
       Load Issue
            ↓
     Load Repository
            ↓
       Issue Triage
            ↓
 Investigation Planning
            ↓
 Repository Investigation
            ↓
   Root-Cause Analysis
            ↓
    Evidence Assessment
      ├── Continue
      ├── Sufficient
      └── Budget Exhausted
            ↓
        Fix Planner
            ↓
    Human-in-the-Loop
```

V1 is intentionally read-only.

It does not automatically:

- modify repository files,
- install unknown dependencies,
- run arbitrary project code,
- execute arbitrary shell commands,
- create branches,
- create pull requests,
- accept its own fix plan.

---

## V1 Milestones

### Milestone 1 — Project Foundation

- `uv`-managed Python project
- `src/` package layout
- Hatchling build configuration
- LangGraph `StateGraph`
- shared typed graph state
- mock issue and repository data

### Milestone 2 — Structured Issue Triage

Structured Pydantic output extracts:

- issue type
- symptoms
- expected behavior
- actual behavior
- error clues
- reproduction clues

Issue comments can be included as behavioral context during normal runs.

### Milestone 3 — Repository Investigation Tools

Read-only tools:

- `search_repository(repo_url, query)`
- `read_file(repo_url, path, ref=None)`
- `find_tests(repo_url, query, repo_files)`

Tools are tested independently so retrieval failures can be separated from planner/reasoning failures.

### Milestone 4 — Bounded Adaptive Investigation Loop

The planner chooses one repository action at a time and replans after every observation.

Investigation history is accumulated in graph state and a hard round budget prevents uncontrolled execution.

The planner is biased toward turning discovery into evidence:

```text
search_repository
        ↓
     read_file
        ↓
     read_file
        ↓
 read_file / find_tests
```

Known relevant uninspected files are preferred over repeated broad searches.

### Milestone 5 — Root-Cause Hypotheses and Evidence Sufficiency

IssueTrace maintains structured reasoning with:

- hypothesis
- supporting evidence
- contradicting evidence
- missing evidence
- inferences
- confidence

Evidence and inference are deliberately separated.

A search result is only a candidate path. It does not become implementation evidence until the file is read.

Evidence sufficiency is independent of the investigation budget:

```text
Enough evidence?
├── Yes → finish
└── No
    ├── budget remains → continue
    └── budget exhausted → stop inconclusive
```

The agent is therefore allowed to finish without a confident answer.

### Milestone 6 — Evidence-Grounded Fix Planner

The Fix Planner produces:

- fix summary
- confirmed files to modify
- candidate files to modify
- recommended changes
- assumption-dependent changes
- tests to add/update
- implementation risks
- open questions
- implementation confidence

When evidence is incomplete, speculative implementation targets remain candidates instead of being promoted to confirmed files.

### Milestone 7 — Human-in-the-Loop Review

The graph pauses before the final decision using LangGraph interrupts.

The human reviewer can choose:

- `approve`
- `reject`
- `investigate_more`

`investigate_more` reopens the graph with a small additional investigation budget and feeds reviewer feedback back into planning.

### Milestone 8 — Real Public GitHub Investigation

IssueTrace moved from mock data to real public repositories.

Implemented integration includes:

- issue loading
- issue comments
- repository metadata
- recursive repository tree discovery
- authenticated current-branch GitHub code search
- historical raw file retrieval
- repository test discovery
- safe GitHub repository URL parsing
- optional fine-grained GitHub PAT authentication

Real-world testing also hardened planner behavior:

1. read discovered relevant files before searching again,
2. inspect files named by missing evidence,
3. use search primarily for discovery,
4. avoid unnecessary consecutive searches,
5. avoid rereading already inspected files.

### Milestone 9 — Persistent Checkpointing

IssueTrace uses persistent SQLite checkpointing so interrupted graph execution can survive process restarts.

Checkpoint database:

```text
issuetrace_checkpoints.sqlite
```

Fresh thread IDs are used for clean evaluation runs.

### Milestone 10 — Historical Evaluation and Retrieval Redesign

Milestone 10 evaluated IssueTrace against real closed issues at their historical **pre-fix** repository state.

Two state fields support this:

```text
repo_ref
evaluation_mode
```

When `evaluation_mode=True`:

- repository reads target the historical SHA/tag,
- issue comments are excluded to reduce post-fix leakage.

The milestone exposed the largest V1 architecture defect: historical search originally matched only file paths, not file contents.

For example:

```text
query: deployGitStack
```

could not discover:

```text
src/lib/server/git.ts
```

even when that function existed inside the file.

This was fixed with an exact-ref repository snapshot architecture.

---

## Historical Repository Search

### Why GitHub code search was not enough

Current-branch GitHub code search is useful for live repositories, but IssueTrace evaluation needs search against arbitrary historical refs.

The first fallback searched only filenames and paths, which was insufficient for symbol discovery.

### Final V1 approach

IssueTrace now downloads the exact historical repository snapshot once and searches it locally.

```text
repo + historical ref
        ↓
download exact-ref ZIP snapshot
        ↓
extract searchable text/source files
        ↓
cache snapshot
        ↓
local content/symbol search
```

This avoids hundreds of GitHub Contents API requests and prevents default-branch leakage.

Historical search:

- prioritizes implementation source,
- keeps tests as supporting evidence,
- deprioritizes docs/examples,
- returns path + matching source snippet.

Example:

```text
typer/core.py
669: def value_from_envvar(self, ctx: _click.Context) -> Any:
670: rv = self.resolve_envvar_value(ctx)
```

This gives the planner context about *why* a candidate file matched instead of returning only a filename.

---

## Current Architecture

```text
START
  ↓
Load Issue
  ↓
Load Repository Metadata / Historical Ref
  ↓
Issue Triage Agent
  ↓
Investigation Planner
  ↓
Repository Investigator
  ↓
Persistent MCP Client
  ↓
Repository MCP Server
  ├── Tool: search_repository
  ├── Tool: find_tests
  └── Resource: repo://file/{repo}/{ref}/{path}
  ↓
GitHub REST / Exact-Ref Snapshot Layer
  ↓
Root-Cause Analyst
  ↓
Evidence Assessment
  ├── Insufficient + Budget Remaining → Investigation Planner
  ├── Insufficient + Budget Exhausted → Inconclusive Investigation
  └── Sufficient
           ↓
     Constraint Analysis
           ↓
   Fix Strategy Evaluation
           ↓
      Draft Fix Plan
           ↓
      Fix Plan Audit
      ├── Evidence gap → bounded investigation
      ├── Plan problem → bounded revision
      ├── Approved
      └── Budget exhausted
           ↓
      Human Review
      ├── Investigate More
      ├── Reject
      └── Approve
           ↓
   Patch Proposal Generation
           ↓
 Deterministic Diff Construction
           ↓
      Patch Validation
           ↓
        Test Planning
      ├── No grounded target → END
      └── Grounded target
               ↓
     Prepare Test Execution
               ↓
  Exact-Ref Isolated Workspace
               ↓
      Apply Validated Patch
               ↓
 Controlled Pytest Execution
               ↓
              END
```

V2 still does not modify the original repository checkout. Patch application and test execution happen only inside an isolated temporary workspace materialized from the exact repository ref investigated by the agent.

---

## MCP Integration

IssueTrace now exposes its repository investigation layer through the Model Context Protocol (MCP) instead of calling every repository capability directly from the LangGraph node.

```text
LangGraph
   ↓
Persistent IssueTrace MCP Client
   ↓  stdio
IssueTrace Repository MCP Server
   ├── search_repo            (tool)
   ├── find_repository_tests  (tool)
   └── repo://file/...        (resource template)
   ↓
Existing GitHub / historical snapshot layer
```

### Capability mapping

| Investigation action | MCP primitive | Server capability |
|---|---|---|
| `search_repository` | Tool | `search_repo` |
| `find_tests` | Tool | `find_repository_tests` |
| `read_file` | Resource | `repo://file/{repo}/{ref}/{path}` |

Repository names and nested file paths are URI-encoded by the client. Historical SHAs/tags are passed directly, while the sentinel `default` represents a default-branch read and is translated back to `ref=None` inside the MCP server.

### Persistent MCP lifecycle

The final client keeps one MCP session alive for the whole investigation:

```text
connect once
→ initialize once
→ search / read / find tests
→ human-review interrupt
→ resume investigation
→ close once
```

The same session was verified to survive a LangGraph `interrupt` → `investigate_more` → resume cycle.

### Async LangGraph + checkpointing

Because repository execution now awaits MCP calls, `execute_investigation_tool` is asynchronous and the graph uses `ainvoke()` / `aget_state()`.

Persistent checkpointing therefore uses `AsyncSqliteSaver` with `aiosqlite` instead of the earlier synchronous `SqliteSaver`. The checkpoint database remains:

```text
issuetrace_checkpoints.sqlite
```

---

## Agent Roles

### Issue Triage Agent

Transforms the issue title/body/comments into structured problem context.

### Investigation Planner

Chooses the single best next repository action based on:

- issue context,
- current hypothesis,
- missing evidence,
- prior observations,
- repository structure,
- inspected files,
- reviewer feedback.

### Repository Investigator

Executes safe, read-only repository operations selected by the planner.

### Root-Cause Analyst

Maintains evidence-backed hypotheses and distinguishes direct repository evidence from inference.

### Evidence Assessor

Determines whether the current evidence is genuinely sufficient to establish a likely failure mechanism.

It does not consider investigation budget or round limits.

### Fix Planner

Produces an evidence-grounded implementation plan with confirmed targets, candidate targets, tests, risks, open questions, and confidence.

### Human Reviewer

Can approve, reject, or request more investigation.

---

## Evidence-First Design

IssueTrace explicitly separates direct evidence from inference.

### Examples of evidence

- inspected source code
- inspected tests
- configuration
- dependency declarations
- issue descriptions
- issue comments in normal mode
- repository structure
- historical source at the selected ref

### Examples of inference

- assumptions about framework behavior
- likely execution paths not yet inspected
- suspected library behavior
- guessed relationships between discovered files
- speculative fix strategies

A discovered path is not implementation evidence until its contents are inspected.

A plausible hypothesis is not considered sufficient simply because the round budget is exhausted.

---

## V1 Evaluation

V1 was evaluated against three real issues using historical pre-fix repository states.

### Case 1 — `vercel-labs/skills` #1808

Issue:

```text
skills update re-resolves github.com lock entries through GH_HOST
```

Historical ref:

```text
65658a84d05961bbd0e2ea1afedb976946131315
```

After the historical-search redesign, IssueTrace correctly traced the failure mechanism through:

- `buildUpdateInstallSource`
- `src/update-source.ts`
- `GH_HOST`
- `src/source-parser.ts`
- `getGitHubHost`
- `src/add.ts`

Result:

- failure mechanism: correct
- evidence discipline: strong
- production fix strategy: partial

The agent understood the host re-resolution regression but did not independently arrive at the maintainer's exact strategy of pinning public-GitHub child-process `GH_HOST` while preserving Enterprise/generic Git behavior.

### Case 2 — `Finsys/dockhand` #1162

Issue:

```text
Git stack not reflecting deletes from repo
```

Historical ref:

```text
v1.0.32
```

After the retrieval redesign, IssueTrace found the deployment implementation and identified copy-over behavior using `cpSync`.

Result:

- failure mechanism: correct
- evidence: sufficient after additional investigation
- fix strategy: partial

The agent proposed cleaning the destination before copying, but the production implementation had to preserve runtime-created data and therefore tracked previously Git-synced files and deleted only stale tracked files.

### Case 3 — `fastapi/typer` #1787

Issue:

```text
envvar not working for typer.Option in 0.26.0
```

Historical ref:

```text
959a356fec72cedcfd4ee3f84790789f8e961989
```

The improved search led the graph to `typer/core.py`, where it found the exact defect:

```python
def value_from_envvar(...):
    rv = self.resolve_envvar_value(ctx)

    if rv is None:
        return None

    # missing:
    return rv
```

Result:

- root cause: exact
- evidence: sufficient
- confidence: high
- fix plan: exact
- completed within the original four-round investigation budget

### Final V1 benchmark summary

| Case | Root Cause | Evidence | Fix Plan |
|---|---|---|---|
| Typer #1787 | Exact | Sufficient | Exact |
| Dockhand #1162 | Exact failure mechanism | Sufficient after extra investigation | Partial |
| Skills #1808 | Exact failure mechanism | Strong/cautious | Partial |

The main V1 limitation is therefore no longer repository discovery.

It is:

> IssueTrace can often identify the concrete failure mechanism, but a production-quality fix may require broader invariants, compatibility requirements, preservation constraints, or maintainer-specific design decisions that are not fully discovered during the bounded investigation.

---

## Real-World Validation Before Milestone 10

Milestone 8 was validated against an Invoice Ninja issue where the Tasks tab displayed incorrect human-readable time.

The investigation followed a path similar to:

```text
search_repository("Tasks tab invoice")
→ read_file("app/Livewire/TasksTable.php")
→ read_file("resources/views/.../tasks-table.blade.php")
```

The rendered duration path exposed:

```php
\Carbon\CarbonInterval::seconds($task->calcDuration())
    ->cascade()
    ->forHumans()
```

This connected the issue symptom to the actual rendering code and allowed the agent to stop once evidence became sufficient.

---

## Controlled V2 — Milestones 1–5

V2 extends the frozen V1 investigation system without changing the validated V1 retrieval philosophy.

The design goal is:

```text
deeper reasoning
→ safer fix plan
→ evidence-grounded patch
→ isolated validation
→ test evidence
→ human-controlled next steps
```

### V2 Milestone 1 — Constraint / Invariant Discovery

Before choosing a fix, IssueTrace now extracts confirmed invariants, inferred constraints, compatibility requirements, preservation requirements, risky assumptions, additional evidence needed, and confidence. Constraint analysis is grounded only in inspected repository evidence.

### V2 Milestone 2 — Fix Strategy Evaluation

IssueTrace compares candidate implementation strategies before producing the final plan. It records candidate strategies, rejected strategies, the selected strategy, selection reason, unresolved risks, and confidence.

### V2 Milestone 3 — Hardened Fix Planner

The fix planner is audited before human review:

```text
Constraint Analysis
→ Strategy Evaluation
→ Draft Fix Plan
→ Fix Plan Audit
   ├── plan problem → bounded revision
   ├── evidence problem → bounded investigation
   ├── approved → Human Review
   └── budget exhausted → Human Review
```

The audit checks unsupported modification files, unsupported implementation details, scope expansion, violated constraints, missing risks/questions, confidence mismatch, and whether more investigation is required.

A key safety rule is preserved: human approval of a fix plan is not permission to modify candidate files. Only `files_to_modify` are writable patch targets.

### V2 Milestone 4 — Patch Generation

The first patch generator let the LLM emit raw unified diffs. Runtime validation exposed malformed hunk headers and invalid hunk serialization, so the architecture was hardened.

The final flow is:

```text
LLM proposes exact original snippet + exact replacement snippet
→ IssueTrace verifies the original snippet occurs exactly once
→ IssueTrace deterministically constructs a unified diff
→ structural validation
→ semantic validation
```

The structural validator checks exact file headers, hunk-header syntax, hunk-body prefixes, hunk line counts, and one-file scope. For `fastapi/typer` #1787, the hardened generator produced the exact missing-return fix in `typer/core.py`.

### V2 Milestone 5 — Controlled Test Execution

Validated patches can now be tested inside an isolated exact-ref repository workspace.

```text
exact investigated ref
→ full GitHub codeload archive
→ temporary workspace
→ structural re-validation
→ git apply --check
→ apply patch only in temp workspace
→ controlled pytest execution
```

The LLM selects only logical repository test targets; it never emits the shell command. Existing tests are preferred, and when no suitable existing test is grounded in repository evidence, execution is skipped rather than inventing a test.

The executor constructs `<current Python> -m pytest <validated targets>` deterministically with `shell=False`, workspace-bound path validation, timeout enforcement, and captured stdout/stderr/exit code. It does not install project dependencies automatically.

Smoke tests verified `skipped_no_test_targets`, `passed`, `failed`, and `timed_out` outcomes.

---

## Safety

IssueTrace keeps write-oriented V2 capabilities deliberately constrained:

- bounded repository investigation
- no arbitrary shell execution
- no LLM-generated executable commands
- no automatic dependency installation
- no writes to the original/historical retrieval snapshot
- patch generation only for confirmed `files_to_modify`
- `candidate_files_to_modify` are not writable
- deterministic structural patch validation
- `git apply --check` before isolated patch application
- exact-ref temporary workspaces for runtime validation
- controlled pytest execution with validated repository targets
- explicit timeout and captured execution evidence
- no automatic branch creation
- no automatic pull-request creation
- no automatic self-approval of a patch

V1 repository investigation remains read-only. V2 patch application is currently limited to disposable test workspaces.

---

## LLM Providers Used During Development

The LLM layer is isolated from graph orchestration so providers can change without redesigning the workflow.

Providers/models evaluated during V1 included:

- Groq — `openai/gpt-oss-120b`
- Google Gemini models
- NVIDIA Nemotron
- Meta Muse Spark
- Cerebras — `gpt-oss-120b`

Cerebras GPT-OSS-120B became the practical V1 evaluation model because it provided very high inference speed, reliable structured output, and strong evidence discipline for a multi-call graph.

Provider choice is not hard-coded into the graph architecture.

---

## Tech Stack

- Python 3.12+
- LangGraph
- LangChain
- MCP Python SDK 2.0
- Pydantic
- httpx
- python-dotenv
- uv
- Hatchling
- SQLite / aiosqlite
- GitHub REST API
- GitHub codeload/archive snapshots for historical evaluation and isolated V2 workspaces
- Python `difflib` for deterministic unified-diff generation
- Git CLI (`git apply --check` / `git apply --no-index`) for isolated patch validation/application
- pytest for controlled targeted test execution

---

## Project Structure

```text
open-source-issue-agent/
├── src/
│   └── issue_agent/
│       ├── __init__.py
│       ├── github_client.py
│       ├── graph.py
│       ├── llm.py
│       ├── mcp_client.py
│       ├── mcp_server.py
│       ├── mock_data.py
│       ├── models.py
│       ├── patch_utils.py
│       ├── state.py
│       ├── test_runner.py
│       └── tools.py
├── docs/
│   ├── V1_MILESTONES_DEBUGGING.md
│   └── V2_MILESTONES_DEBUGGING.md
├── main.py
├── pyproject.toml
├── uv.lock
├── .env
├── .gitignore
└── README.md
```

Local inspection/debug helpers and the SQLite checkpoint database are intentionally kept out of version control.

---

## Setup

Clone the repository:

```bash
git clone https://github.com/debojit11/IssueTrace.git
cd IssueTrace
```

Install dependencies:

```bash
uv sync
```

Create a `.env` file.

Example:

```env
GITHUB_TOKEN=your_github_token
CEREBRAS_API_KEY=your_cerebras_api_key
GROQ_API_KEY=your_groq_api_key
GOOGLE_API_KEY=your_google_api_key
MODEL_API_KEY=your_meta_model_api_key
NVIDIA_API_KEY=your_nvidia_api_key
```

Only configure providers you intend to use.

`GITHUB_TOKEN` should be a read-only token appropriate for public-repository access.

Never commit `.env` or API tokens.

Run IssueTrace:

```bash
uv run python main.py
```


---

## Roadmap

### V1 — Complete

- [x] Milestone 1 — Project skeleton and graph state
- [x] Milestone 2 — Structured issue triage
- [x] Milestone 3 — Repository search/read tools
- [x] Milestone 4 — Bounded adaptive investigation loop
- [x] Milestone 5 — Root-cause hypotheses and evidence sufficiency
- [x] Milestone 6 — Evidence-grounded fix planner
- [x] Milestone 7 — Human-in-the-loop review and investigate-more routing
- [x] Milestone 8 — Real public GitHub repositories/issues
- [x] Milestone 9 — Persistent SQLite checkpointing
- [x] Milestone 10 — Historical multi-issue evaluation and retrieval redesign

### MCP Phase — Complete

- [x] MCP architecture
- [x] MCP resources
- [x] MCP tools
- [x] MCP prompts
- [x] MCP lifecycle
- [x] local MCP server
- [x] persistent MCP client
- [x] LangGraph + MCP integration
- [x] async SQLite checkpointing with `AsyncSqliteSaver`
- [x] MCP session reuse across human-review interrupt/resume

### V2 — Controlled Patch/Test Workflow

- [x] V2 M1 — Constraint / Invariant Discovery
- [x] V2 M2 — Fix Strategy Evaluation
- [x] V2 M3 — Hardened Fix Planner
- [x] V2 M4 — Patch Generation
- [x] V2 M5 — Controlled Test Execution
- [ ] V2 M6 — Patch Evaluation + Regression Analysis
- [ ] V2 M7 — Human Review of Patch/Test Evidence
- [ ] V2 M8 — Planner + Investigation Budget Improvements
- [ ] V2 M9 — Evidence Sufficiency Calibration
- [ ] V2 M10 — Optional Branch / PR Workflow

---

## Current Known Limitations

1. **Root-cause quality can still exceed production-fix quality.** Constraint discovery and strategy evaluation reduce this gap, but broader maintainer-specific invariants can still be missed.
2. **The investigation loop remains bounded.** Complex issues may remain inconclusive within the configured round budget.
3. **Historical search snapshots intentionally prioritize searchable text/source files.** V2 test workspaces use the full exact-ref archive, but investigation retrieval still excludes large binary/non-text content.
4. **Controlled test execution currently targets pytest-style Python tests.** Cross-language runners and repository-specific policies are not yet generalized.
5. **IssueTrace does not install project dependencies automatically.** Missing dependencies are captured as execution evidence rather than silently installed.
6. **A missing grounded existing test causes a safe skip.** V2 M5 does not synthesize and write new tests merely to force execution.
7. **Patch evaluation/regression reasoning is not yet implemented.** Raw execution evidence is captured in M5; interpretation belongs to V2 M6.
8. **No branch or pull-request workflow exists yet.** Repository writes outside disposable test workspaces remain deferred.
9. **Issue comments are excluded during historical evaluation.** This reduces post-fix leakage but can remove legitimate behavioral clues available to a real maintainer.

---

## Engineering Notes

Detailed engineering records are split by major version to keep the documentation readable:

```text
docs/V1_MILESTONES_DEBUGGING.md
docs/V2_MILESTONES_DEBUGGING.md
```

---

## License

This project is licensed under the MIT License. See `LICENSE` for details.

# IssueTrace V1 — Milestones 1–10: Problems, Debugging, and Fixes

This document records the main engineering problems encountered while building IssueTrace V1, how each problem was diagnosed, and the changes that resolved it.

IssueTrace uses one shared-state LangGraph workflow with role-specialized nodes, rather than independently collaborating agents.

IssueTrace V1 was developed incrementally: first with mock data, then with real GitHub repositories, then persistence, historical evaluation, and finally a benchmark-driven retrieval redesign.

---

## Milestone 1 — Project Foundation

### Goal

Create the smallest working LangGraph application with a shared state and predictable package layout.

The initial project included:

- a `uv`-managed Python environment,
- `src/issue_agent/` package layout,
- Hatchling packaging,
- a LangGraph `StateGraph`,
- a shared `TypedDict` state,
- mock issue and repository data,
- a small runnable entry point.

### Problems encountered

The first risk was architectural: if issue loading, planning, tool execution, reasoning, and output formatting were mixed together, later debugging would be difficult.

Another early concern was state design. IssueTrace needed to preserve evidence gathered across several graph turns while still allowing individual nodes to return only partial state updates.

### Debugging approach

The project was kept deliberately small and mock-driven. Each node was made independently observable with console output before real GitHub integration was attempted.

The graph state became the central contract between nodes. Fields were added explicitly for issue context, investigation actions, evidence, hypotheses, fix plans, review state, and later persistence/evaluation metadata.

### Fix / design decision

IssueTrace adopted a clear pipeline:

```text
START
  ↓
load_issue
  ↓
load_repository
  ↓
triage_issue
  ↓
plan_investigation
  ↓
execute_investigation_tool
  ↓
analyze_root_cause
  ↓
assess_evidence
```

This made later failures easier to classify as state, planner, tool, reasoning, or routing problems.

---

## Milestone 2 — Structured Issue Triage

### Goal

Turn an unstructured GitHub issue into structured investigation context.

The triage model extracts:

- issue type,
- symptoms,
- expected behavior,
- actual behavior,
- error clues,
- reproduction clues.

### Problems encountered

Free-form LLM output was too fragile for downstream graph logic. The planner and root-cause analyst needed predictable fields rather than prose that might change shape between runs.

### Debugging approach

Triage was separated into a structured Pydantic schema and tested before being used by the rest of the graph.

### Fix

Structured output was introduced for triage, making the graph deterministic at the interface level even though model reasoning remained probabilistic.

Issue comments were also included as supporting behavioral context during normal investigation. Later, evaluation mode deliberately excluded comments to reduce post-fix leakage.

---

## Milestone 3 — Repository Investigation Tools

### Goal

Give the planner a small set of safe, read-only repository tools.

Initial tools:

```text
search_repository
read_file
find_tests
```

### Problems encountered

A major design concern was whether tool failures would be confused with model reasoning failures. A bad query, API failure, missing file, or planner choosing the wrong path are different problems.

### Debugging approach

Repository tools were tested independently from the graph so retrieval failures could be isolated before blaming planning or reasoning.

### Fix

Tool execution became a dedicated graph node and repository operations remained read-only. This separation later became critical during historical evaluation.

---

## Milestone 4 — Bounded Adaptive Investigation Loop

### Goal

Move beyond a fixed chain and let the planner adapt after every observation.

### Problems encountered

The planner initially had two bad tendencies:

1. repeated repository searches even after useful candidate files had already been discovered,
2. consuming rounds without turning discovery into evidence.

A search result only identifies a possible file. It does not prove anything about the implementation.

### Debugging approach

Investigation history was recorded in state and inspected round by round. The planner was evaluated on the sequence of actions, not just its final answer.

### Fix

The planner was biased toward an evidence-producing progression:

```text
search_repository
    ↓
read_file
    ↓
read_file
    ↓
read_file / find_tests
```

Rules encouraged reading exact known uninspected paths, reading files named by missing evidence, avoiding unnecessary consecutive searches, and avoiding rereads.

The loop also received a hard investigation budget to guarantee bounded execution.

---

## Milestone 5 — Root-Cause Hypotheses and Evidence Sufficiency

### Goal

Separate plausible reasoning from verified evidence.

### Problems encountered

The most important issue was that a bounded agent can easily confuse:

```text
we ran out of rounds
```

with:

```text
we have enough evidence
```

That would create false confidence.

Another problem was that hypotheses could sound convincing even when only search paths had been discovered.

### Debugging approach

The state was split into explicit fields:

- supporting evidence,
- contradicting evidence,
- missing evidence,
- inferences,
- confidence,
- enough evidence.

Search results were deliberately treated as discovery rather than source-code evidence.

### Fix

Evidence sufficiency became independent of investigation budget:

```text
Enough evidence?
├── Yes → finish investigation
└── No
    ├── budget remains → continue
    └── budget exhausted → stop inconclusive
```

This became one of the strongest safety properties in V1. Across later evaluations, the model repeatedly chose `enough_evidence=False` instead of inventing certainty.

---

## Milestone 6 — Evidence-Grounded Fix Planner

### Goal

Generate a fix plan that reflects the quality of the evidence.

### Problems encountered

Early fix plans could promote speculative files or changes as if they were confirmed. A plausible implementation target is not the same as a verified one.

### Debugging approach

Fix-plan outputs were checked against the actual evidence gathered by the graph.

### Fix

The fix-plan schema was expanded to include:

- fix summary,
- files to modify,
- candidate files to modify,
- recommended changes,
- assumption-dependent changes,
- tests to add/update,
- risks,
- open questions,
- implementation confidence.

When evidence was insufficient, unverified non-test files were downgraded to candidate files instead of confirmed modification targets.

---

## Milestone 7 — Human-in-the-Loop Review

### Goal

Pause before final acceptance and let a human control the next action.

### Problems encountered

A one-shot approve/reject review was too restrictive. Sometimes the plan was promising but clearly needed another focused investigation pass.

### Debugging approach

The graph was tested with LangGraph interrupts and resumed state.

### Fix

Three review decisions were implemented:

- `approve`,
- `reject`,
- `investigate_more`.

`investigate_more` reopens the graph with a small additional budget and feeds reviewer feedback back into planning.

---

## Milestone 8 — Real Public GitHub Investigation

### Goal

Replace mock repository data with real GitHub repositories and issues.

### Implemented integration

- issue loading,
- issue comments,
- repository metadata,
- recursive repository tree loading,
- authenticated GitHub code search,
- raw file retrieval,
- test discovery,
- safe repository URL parsing,
- optional GitHub token authentication.

### First major real-world validation

IssueTrace was tested against an Invoice Ninja issue where the Tasks tab showed an incorrect human-readable duration.

The planner eventually followed a useful path:

```text
search repository
→ read app/Livewire/TasksTable.php
→ read the corresponding Blade view
```

The view exposed the duration rendering path using `CarbonInterval`.

### Problems exposed

This validation revealed two agent-design problems:

1. investigation budget was influencing evidence sufficiency,
2. the planner could repeatedly search instead of reading already discovered files.

### Fixes

Both were corrected:

- evidence sufficiency became budget-independent,
- planner priority was hardened toward reading known relevant files.

This was the point where IssueTrace began behaving like a real repository investigator instead of an LLM wrapped around GitHub search.

---

## Milestone 9 — Persistent Checkpointing

### Goal

Allow interrupted runs to survive process restarts.

### Problems encountered

The earlier in-memory checkpointer was sufficient during development but could not preserve a paused human-review workflow across processes.

### Debugging approach

The graph was run, paused, the process restarted, and the same thread resumed.

### Fix

IssueTrace moved to persistent SQLite checkpointing using LangGraph `SqliteSaver`.

> Post-V1 note: MCP integration later made repository execution asynchronous, so runtime checkpointing was migrated to `AsyncSqliteSaver` with `aiosqlite` while keeping the same SQLite checkpoint database.

Checkpoint database:

```text
issuetrace_checkpoints.sqlite
```

Fresh thread IDs are used for clean evaluation runs.

---

## Milestone 10 — Evaluation Across Real Issues

Milestone 10 was the most important debugging milestone in V1 because it exposed a system-level retrieval defect that was initially easy to mistake for an LLM reasoning problem.

### Evaluation mode

Historical evaluation introduced:

- `repo_ref`,
- `evaluation_mode=True`.

In evaluation mode:

- repository files are read at the historical pre-fix SHA/tag,
- issue comments are excluded to reduce post-fix leakage.

The goal is to make the agent investigate the repository as it existed before the real fix.

---

# Historical Search Problem

## Initial implementation

GitHub code search works well for current repository state, but arbitrary historical SHA/tag search is not reliably supported.

The first V1 fallback therefore searched only the historical repository tree:

```python
for path in repo_files:
    if query_term in path.lower():
        ...
```

### Why this was serious

The function did not search file contents.

A query such as:

```text
deployGitStack
```

was compared against paths like:

```text
src/lib/server/git.ts
src/lib/server/stacks.ts
```

The symbol could exist inside the file, but historical search could not discover it.

Once `read_file(path)` was called, IssueTrace could inspect the entire file. The failure happened earlier: relevant files could not be discovered.

---

# Evaluation Case 1 — vercel-labs/skills #1808

## Issue

`skills update` re-resolved public GitHub lock entries through `GH_HOST`, causing updates to be redirected to an unrelated GitHub Enterprise host.

Historical ref:

```text
65658a84d05961bbd0e2ea1afedb976946131315
```

## Before retrieval redesign

The agent reasoned about update-source behavior but historical symbol search could not reliably follow implementation symbols such as `getGitHubHost`.

The model remained cautious about evidence but generated the wrong implementation strategy.

## Real fix

The merged fix did not simply replace shorthand with `sourceUrl`.

Instead, it:

- pinned public GitHub update subprocesses to `GH_HOST=github.com`,
- preserved GitHub Enterprise and generic Git behavior,
- passed the locked skill name during global updates,
- added regression coverage.

## Lesson

The model understood much of the failure mechanism, but retrieval could not consistently expose enough of the execution path.

---

# Evaluation Case 2 — Finsys/dockhand #1162

## Issue

Git stack synchronization copied new/changed files but did not reflect deletions and renames.

Historical ref:

```text
v1.0.32
```

## Before retrieval redesign

IssueTrace found the scheduler and discovered that it delegated to `deployGitStack`, but historical search could not locate that symbol's implementation.

The agent correctly stayed inconclusive.

## Real fix

The production fix was more nuanced than `rsync --delete` or deleting the entire target directory.

Dockhand had to preserve runtime-created files. The fix introduced tracking of previously synced files and selectively removed stale Git-managed files.

## Lesson

Again, evidence discipline was strong, but historical symbol discovery prevented the graph from reaching the implementation that mattered.

---

# Evaluation Case 3 — fastapi/typer #1787

## Issue

`envvar` worked for `typer.Argument` but stopped working for `typer.Option` in Typer 0.26.0.

Historical ref:

```text
959a356fec72cedcfd4ee3f84790789f8e961989
```

## Before retrieval redesign

All four rounds were spent searching variants of the Option implementation:

```text
class Option
class Option
Option(
Option =
```

The planner never reached `typer/core.py`.

The model ended inconclusive, which was safer than inventing evidence.

## Real fix

The bug was a missing return in `TyperOption.value_from_envvar()`:

```python
rv = self.resolve_envvar_value(ctx)

if rv is None:
    return None

# missing:
return rv
```

---

# First Attempt to Fix Historical Search

The first content-aware implementation tried to fetch every historical source file individually through the GitHub Contents API.

It used parallel requests and cached file contents.

## Failure

The first search returned:

```text
[]
```

A targeted file read revealed the real cause:

```text
403 rate limit exceeded
```

The function had also swallowed fetch exceptions:

```python
except Exception:
    return path, ""
```

so rate-limit failures looked exactly like empty search results.

## Lesson

The search logic was not the main problem. The architecture was making hundreds of API requests per repository.

Reducing thread count would only make the same design slower.

---

# Final Historical Retrieval Architecture

## Repository snapshot

IssueTrace now downloads the exact historical repository snapshot once:

```text
repo + ref
   ↓
GitHub archive / codeload ZIP
   ↓
extract searchable text/source files
   ↓
cache snapshot in memory
   ↓
perform all searches locally
```

Benefits:

- exact historical-ref correctness,
- one archive download instead of hundreds of API calls,
- no default-branch leakage,
- cheap repeated symbol search,
- predictable performance.

The snapshot is cached by:

```text
(repo_url, repo_ref)
```

---

# Ranking and Search-Snippet Debugging

After content search worked, another problem appeared.

A search for:

```text
envvar
```

ranked docs and tutorial tests above production implementation code.

The original scoring rewarded exact occurrences similarly and broke many ties alphabetically.

## First ranking adjustment

Source files were boosted while docs/examples were penalized.

This improved results, but file paths alone still required the planner to guess why each file matched.

## Final improvement: search snippets

Historical search now returns path + nearby matching lines.

Example:

```text
typer/core.py
669: def value_from_envvar(self, ctx: _click.Context) -> Any:
670: rv = self.resolve_envvar_value(ctx)
```

instead of only:

```text
typer/core.py
```

This gives the planner semantic context without reading every candidate file.

Implementation source is prioritized over docs/examples, while tests remain available as supporting evidence.

---

# Post-Fix Evaluation

## Typer #1787

With the new historical search:

```text
search "class Option"
→ read typer/models.py
→ read typer/_click/core.py
→ read typer/core.py
```

Within the original four-round budget, IssueTrace found the exact defect:

```text
TyperOption.value_from_envvar lacks the non-None return
```

Result:

- root cause: exact,
- confidence: high,
- evidence sufficient: yes,
- fix plan: exact,
- no extra investigation required.

This was a clear end-to-end success.

---

## Dockhand #1162

With the new historical search:

```text
search "git stack sync"
→ search syncGitStack
→ read src/lib/server/git.ts
→ search deployStack
→ read src/lib/server/stacks.ts
```

IssueTrace correctly identified the real failure mechanism:

```text
cpSync copy-over behavior leaves stale files
```

The evidence became sufficient and confidence became high.

However, the proposed fix was too destructive:

```text
clean the target directory before copying
```

The real production solution tracked Git-managed files and deleted only stale tracked files so runtime-created data would survive.

Result:

- failure mechanism: correct,
- evidence: sufficient,
- fix plan: partially correct but unsafe compared with maintainer design.

This revealed a reasoning/fix-planning limitation rather than a retrieval limitation.

---

## Skills #1808

With the new historical search, IssueTrace successfully traced:

```text
buildUpdateInstallSource
→ update-source.ts
→ GH_HOST
→ source-parser.ts
→ getGitHubHost
→ add.ts
```

The agent correctly identified the failure mechanism:

```text
path-targeted public GitHub updates emit shorthand
→ shorthand is re-resolved using ambient GH_HOST
→ update may target Enterprise instead of github.com
```

This closely matches the real root cause.

However, the proposed implementation strategy still favored using the stored full URL instead of the maintainer's approach of pinning public GitHub child-process `GH_HOST` to `github.com` while preserving Enterprise/generic Git behavior.

Result:

- failure mechanism: correct,
- retrieval: successful,
- evidence discipline: strong,
- fix implementation strategy: incomplete/wrong.

---

# Final Milestone 10 Assessment

After the retrieval redesign, the benchmark produced:

| Case | Root Cause | Evidence | Fix Plan |
|---|---|---|---|
| Typer #1787 | Exact | Sufficient | Exact |
| Dockhand #1162 | Exact failure mechanism | Sufficient after extra investigation | Partial |
| Skills #1808 | Exact failure mechanism | Strong but cautious | Partial |

The major V1 retrieval defect was therefore resolved.

The remaining limitation is different:

> IssueTrace can usually identify the concrete failure mechanism once the relevant implementation is discoverable, but its proposed fix may miss broader system invariants, compatibility requirements, preservation constraints, or maintainer-specific design choices.

This is an appropriate V1 limitation.

Continuing to tune against the same benchmark issues would risk overfitting, so retrieval was frozen after Milestone 10.

---

# Model / Provider Debugging During V1

Several providers were evaluated while building IssueTrace.

## Groq GPT-OSS-120B

Quality was strong, but the free-tier TPM limit became a practical bottleneck for a multi-call agentic graph.

## NVIDIA Nemotron

Simple and structured calls worked in isolated tests, but the actual project flow later encountered integration/runtime problems.

## Gemini

Gemini models produced good reasoning, but latency and availability were problematic:

- Gemini 3.7 Flash passed isolated structured tests but encountered a 503 during a full run.
- Gemini 3.6 Flash completed a Case 1 run but took roughly 9.5 minutes.

## Meta Muse Spark

Reasoning quality was strong and conservative, but latency was even higher for the multi-call graph.

## Cerebras GPT-OSS-120B

Cerebras became the practical V1 evaluation model because it provided:

- very high inference speed,
- reliable structured output,
- strong evidence discipline,
- practical paid-tier context/rate limits,
- sub-minute runs in cases where other providers took many minutes.

Payload compression/transport optimization was investigated but intentionally deferred because retrieval quality was a much larger bottleneck than HTTP payload size.

---

# V1 Final State

IssueTrace V1 now includes:

- structured issue triage,
- bounded adaptive planning,
- real GitHub issue/repository loading,
- evidence-first root-cause reasoning,
- safe read-only repository tools,
- exact historical-ref evaluation,
- cached historical repository snapshots,
- content-aware symbol search,
- ranked search results with match snippets,
- explicit evidence sufficiency,
- structured fix plans,
- persistent SQLite checkpointing,
- human-in-the-loop review,
- multi-issue real-world evaluation.

V1 intentionally does **not**:

- modify repository code,
- install arbitrary dependencies,
- execute unknown project code,
- run arbitrary shell commands,
- create branches or pull requests,
- automatically accept its own fix plan.

MCP integration is now complete as a post-V1 capability-layer upgrade. Code modification, controlled test execution, branch creation, and pull-request creation remain deferred to a later V2 workflow.

---

# Post-V1 MCP Integration — Problems, Debugging, and Fixes

After Milestone 10, IssueTrace kept the V1 investigation logic and retrieval behavior frozen and changed the capability boundary instead: repository investigation was moved behind a local Model Context Protocol (MCP) server.

The goal was not to retune benchmark reasoning. It was to standardize how LangGraph accesses repository capabilities while preserving the evidence-producing behavior already validated in V1.

## MCP SDK 2.0 migration

The first learning-server example used the older `FastMCP` import path, but the installed SDK was `mcp==2.0.0`. The server was updated to:

```python
from mcp.server import MCPServer
```

The MCP Inspector then successfully discovered resources, resource templates, tools, and prompts.

The v2 client models also exposed snake_case fields, including:

```text
resourceTemplates → resource_templates
uriTemplate       → uri_template
```

## Repository MCP server

A dedicated `src/issue_agent/mcp_server.py` exposes:

```text
search_repository → MCP tool: search_repo
find_tests        → MCP tool: find_repository_tests
read_file         → MCP resource: repo://file/{repo}/{ref}/{path}
```

The server reuses the existing V1 GitHub and historical-snapshot layer instead of reimplementing retrieval.

## Resource URI encoding and default-branch reads

Repository identifiers and nested file paths contain `/`, so the client URI-encodes them before resource reads.

Historical refs are passed directly. Default-branch reads use the sentinel `default`, which the server translates back to `ref=None`.

Both historical and default-branch reads were validated through MCP.

## Persistent MCP client

The first wrappers started and stopped an MCP server for every repository action. The final `IssueTraceMCPClient` instead owns one stdio transport and one `ClientSession` for the whole investigation:

```text
connect once
→ initialize once
→ search
→ read file
→ find tests
→ further investigation
→ close once
```

## Async LangGraph integration

`execute_investigation_tool` became async and now awaits MCP operations directly. The graph moved to:

```python
await graph.ainvoke(...)
await graph.aget_state(...)
```

This exposed a checkpointing incompatibility because synchronous `SqliteSaver` does not implement async methods. The runtime was migrated to:

```text
AsyncSqliteSaver + aiosqlite
```

while preserving the same `issuetrace_checkpoints.sqlite` database.

## HITL interrupt/resume validation

A multi-round run verified MCP-backed repository actions before human review. A stronger run selected `investigate_more` and successfully continued through:

```text
interrupt
→ resume
→ MCP read_file
→ MCP search_repository
→ evidence reassessment
→ second human-review pause
```

This confirmed that one MCP session can remain usable across LangGraph interrupt/resume within the same process.

## Final MCP architecture

```text
LangGraph Investigation Workflow
           ↓
Persistent IssueTraceMCPClient
           ↓  stdio
IssueTrace Repository MCP Server
   ├── Tool: search_repo
   ├── Tool: find_repository_tests
   └── Resource: repo://file/{repo}/{ref}/{path}
           ↓
Existing GitHub / Historical Snapshot Layer
```

Checkpoint/runtime architecture:

```text
AsyncSqliteSaver
      ↓
async LangGraph execution
      ↓
persistent MCP session
      ↓
HITL interrupt / resume
```

The key result is that MCP changed how IssueTrace accesses repository capabilities without changing the frozen V1 retrieval behavior, evidence model, or bounded investigation policy.

---

# Main Engineering Lessons from V1

1. **Search paths are not evidence.** Discovery and inspection must remain separate.
2. **Investigation budget must not determine truth.** Running out of rounds should produce an inconclusive result, not artificial confidence.
3. **Historical evaluation changes the retrieval problem.** Default-branch code search is not enough for pre-fix SHAs.
4. **Hundreds of historical API file reads are the wrong architecture.** One exact-ref repository snapshot plus local search is faster, safer, and easier to reason about.
5. **Code search should return context, not just filenames.** Matching snippets dramatically improve planner navigation.
6. **Root-cause quality and fix quality are different metrics.** A model can identify the failing mechanism while still missing production constraints.
7. **Conservative uncertainty is a feature.** During failed retrieval runs, IssueTrace stayed inconclusive instead of fabricating evidence.
8. **Evaluation should improve the architecture, not overfit the benchmark.** The historical-search defect was fixed because it generalized across all benchmark cases. V1 was frozen once the remaining failures became fix-planning limitations rather than retrieval defects.

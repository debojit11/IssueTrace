# IssueTrace

IssueTrace is a LangGraph-based agent for investigating open-source GitHub issues, grounding conclusions in repository evidence, producing a constrained fix plan, generating a patch proposal, and validating it in an isolated historical workspace.

It is a shared-state, multi-stage agentic workflow with role-specialized nodes, not a system of independently collaborating agents.

> **Status:** V1 complete and frozen, MCP integration complete, V2 Milestones 1–9 complete.
> **Focus:** Documentation, benchmark reporting, demo, and resume/interview packaging; M10 remains optional and paused.

## What it does

```text
GitHub issue + repository
        ↓
Issue triage
        ↓
Bounded repository investigation
        ↓
Root-cause analysis
        ↓
Evidence sufficiency
        ↓
Constraint / invariant discovery
        ↓
Fix strategy evaluation
        ↓
Audited fix plan
        ↓
Human review
        ↓
Patch proposal + deterministic diff validation
        ↓
Controlled test execution
        ↓
Patch / regression evaluation
        ↓
Human patch review
```

The investigation loop is adaptive rather than a fixed retrieval chain:

```text
observe
→ identify missing evidence
→ search / read / find tests
→ update hypothesis
→ reassess evidence
→ continue or stop
```

A repository search result is only a candidate. It becomes implementation evidence only after the file is read.

## Main design principles

- Evidence and inference are kept separate.
- Investigation is bounded by explicit tool/evidence budgets.
- Exact historical refs are used during evaluation to avoid default-branch leakage.
- Fix planning considers invariants, compatibility requirements, preservation constraints, and risky assumptions.
- Human approval is required before patch/test workflow progression.
- Only confirmed `files_to_modify` are writable patch targets.
- The LLM proposes source edits; unified diffs are constructed deterministically.
- Runtime validation happens only in isolated exact-ref workspaces.
- The model never controls arbitrary shell commands.
- Missing dependencies or grounded tests are surfaced as evidence, not silently worked around.

## Architecture

```text
┌──────────────────────────────┐
│      GitHub Issue Input      │
│  repository URL + issue ID  │
└──────────────┬───────────────┘
               │
               ▼
┌──────────────────────────────┐
│         Issue Triage         │
└──────────────┬───────────────┘
               │
               ▼
┌──────────────────────────────┐
│   Investigation Planner      │
└──────────────┬───────────────┘
               │
               ▼
┌──────────────────────────────┐
│   Repository Investigation   │
│  search / read / find tests  │
└──────────────┬───────────────┘
               │
               │ via persistent MCP client
               ▼
┌──────────────────────────────┐
│      IssueTrace MCP Server   │
│                              │
│  • search_repo               │
│  • find_repository_tests     │
│  • repo://file/{repo}/{ref}  │
└──────────────┬───────────────┘
               │
               ▼
┌──────────────────────────────┐
│ GitHub API / Historical Ref  │
│ exact-ref snapshot + cache   │
└──────────────┬───────────────┘
               │
               ▼
┌──────────────────────────────┐
│      Root-Cause Analyst      │
└──────────────┬───────────────┘
               │
               ▼
┌──────────────────────────────┐
│      Evidence Assessor       │
└──────────────┬───────────────┘
               │
        ┌──────┴───────┐
        │              │
        │ insufficient │ sufficient
        │              │
        ▼              ▼
┌──────────────────┐  ┌──────────────────────────────┐
│ Replan / Inspect │  │ Constraint / Invariant       │
│ more evidence    │  │ Analysis                     │
└─────────┬────────┘  └──────────────┬───────────────┘
          │                           │
          └───────────────┐           ▼
                          │  ┌──────────────────────────────┐
                          │  │ Fix Strategy Evaluation      │
                          │  └──────────────┬───────────────┘
                          │                 │
                          │                 ▼
                          │  ┌──────────────────────────────┐
                          │  │ Draft Fix Plan               │
                          │  └──────────────┬───────────────┘
                          │                 │
                          │                 ▼
                          │  ┌──────────────────────────────┐
                          │  │ Fix Plan Audit               │
                          │  └──────────────┬───────────────┘
                          │                 │
                          │        ┌────────┴─────────┐
                          │        │                  │
                          │        │ evidence gap     │ plan ready
                          │        │                  │
                          └────────┘                  ▼
                                         ┌──────────────────────────────┐
                                         │ Human Fix-Plan Review        │
                                         └──────────────┬───────────────┘
                                                        │ approved
                                                        ▼
                                         ┌──────────────────────────────┐
                                         │ Patch Proposal               │
                                         │ exact snippet replacement    │
                                         └──────────────┬───────────────┘
                                                        │
                                                        ▼
                                         ┌──────────────────────────────┐
                                         │ Deterministic Diff Build     │
                                         │ + Patch Validation           │
                                         └──────────────┬───────────────┘
                                                        │
                                                        ▼
                                         ┌──────────────────────────────┐
                                         │ Controlled Test Planning     │
                                         └──────────────┬───────────────┘
                                                        │
                                                        ▼
                                         ┌──────────────────────────────┐
                                         │ Isolated Exact-Ref Workspace │
                                         │ apply patch + controlled    │
                                         │ pytest / Vitest execution   │
                                         └──────────────┬───────────────┘
                                                        │
                                                        ▼
                                         ┌──────────────────────────────┐
                                         │ Patch / Regression Analysis  │
                                         └──────────────┬───────────────┘
                                                        │
                                                        ▼
                                         ┌──────────────────────────────┐
                                         │ Human Patch Review           │
                                         └──────────────────────────────┘
```

Historical repository search downloads the exact ref once, caches the snapshot, and performs local content/symbol search. Full exact-ref archives are used for isolated patch/test workspaces.

## V2 progress

- [x] M1 — Constraint / Invariant Discovery
- [x] M2 — Fix Strategy Evaluation
- [x] M3 — Hardened Fix Planner
- [x] M4 — Patch Generation
- [x] M5 — Controlled Test Execution
- [x] M6 — Patch Evaluation + Regression Analysis
- [x] M7 — Human Review of Patch/Test Evidence
- [x] M8 — Planner + Investigation Budget Improvements
- [x] M9 — Evidence Sufficiency Calibration + Workflow Stabilization
- [ ] M10 — Optional Branch / PR Workflow

### M8 outcome

M8 focused on general planner and budget behavior rather than benchmark-specific rules:

- audit investigations receive their own active context and bounded evidence budget,
- audit investigation can continue even when the root cause is already sufficient,
- duplicate searches and invalid/duplicate reads are constrained,
- known exact paths are preferred when available,
- search results are consumed before unnecessary rediscovery,
- the planner receives the previous search target when choosing among ranked candidates,
- historical search ranking was hardened to require real query matches,
- GitHub API authentication/rate-limit handling and MCP stdio diagnostics were hardened.

### M9 outcome

M9 completed the end-to-end patch/test/review path and then focused on stabilizing evidence boundaries exposed by real benchmark runs:

- audit requests are tracked individually and resolved only after a successful read semantically answers the request,
- focused audit rereads are allowed once when the current request explicitly requires new evidence from an inspected file,
- unresolved required evidence stops at `fix_plan_blocked` when the audit-investigation budget is exhausted,
- invalid patches terminate at `patch_validation_failed` and cannot reach test planning,
- duplicate exact source snippets are resolved by bounded occurrence selection followed by deterministic slice replacement,
- controlled execution supports Python/pytest and JavaScript/Vitest projects, including pnpm, Bun, Corepack, and Windows executable resolution,
- missing dependencies are distinguished from behavioral test failures and are never installed automatically,
- test-planning evidence is relevance-ranked and bounded, and selected targets must have supplied source evidence,
- all graph model calls currently use Cerebras Gemma 4 31B through the shared `model`, with deterministic temperature configuration,
- the experimental `root_cause_evidence_files` field was removed after it added state/prompt complexity without reliably improving file selection.

The main M9 lesson is that deterministic workflow defects should be fixed in code, while an isolated poor model judgment should not automatically create another state field, node, or loop.

## Historical evaluation

V1/V2 development used real issues at historical pre-fix refs, including:

| Issue | Result |
|---|---|
| `fastapi/typer` #1787 | Fresh M9 stabilization run found the exact missing `return rv`, generated a valid patch, ran focused tests, and reached `patch_approved` |
| `Finsys/dockhand` #1162 | Found the additive-overlay mechanism, but the fresh run overclaimed missing Hawser evidence; the speculative plan was rejected by the human checkpoint |
| `vercel-labs/skills` #1808 | Earlier M9 run completed the full workflow; a later stabilization run found the root cause but proposed a compatibility-risky strategy and was rejected |

The benchmark is used to expose general architectural weaknesses, not to encode issue-specific rules.

## Safety boundaries

IssueTrace does not:

- execute arbitrary LLM-generated shell commands,
- install project dependencies automatically,
- write to the original historical snapshot,
- treat candidate files as writable,
- self-approve patches,
- create branches or pull requests yet.

Patch application and tests run only inside disposable exact-ref workspaces.

## Tech stack

Python 3.12+, LangGraph, LangChain, MCP Python SDK 2.0, Pydantic, httpx, SQLite/aiosqlite, GitHub REST/codeload archives, `difflib`, Git CLI, pytest, `uv`, Hatchling.

## Setup

```bash
git clone https://github.com/debojit11/IssueTrace.git
cd IssueTrace
uv sync
```

Create `.env` with only the providers you use, for example:

```env
GITHUB_TOKEN=...
CEREBRAS_API_KEY=...
GROQ_API_KEY=...
```

Never commit `.env` or API tokens.

Run one of the historical benchmark cases with a fresh checkpoint thread:

```bash
uv run python main.py --case typer --thread-id typer-example-01
uv run python main.py --case dockhand --thread-id dockhand-example-01
uv run python main.py --case skills --thread-id skills-example-01
```

If a run is interrupted by an external/model/API failure, resume the same checkpoint without replaying completed nodes:

```bash
uv run python main.py --case skills --thread-id skills-example-01 --resume
```

Run the deterministic regression suite:

```bash
uv run pytest -q
```

## Current limitations

- LLM reasoning remains stochastic even at temperature `0`; identical issue/ref inputs can produce different hypotheses or strategies.
- A semantic auditor can still incorrectly declare an evidence request resolved. Human review remains a real safety boundary, not a ceremonial step.
- Missing project dependencies can prevent behavioral validation; IssueTrace records the infrastructure limitation instead of installing them.
- M10 does not yet create branches, commits, pushes, or pull requests.

## Engineering notes

Detailed implementation/debugging history lives in:

```text
docs/V1_MILESTONES_DEBUGGING.md
docs/V2_MILESTONES_DEBUGGING.md
```

## License

MIT

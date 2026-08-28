# IssueTrace

IssueTrace is a LangGraph-based agent for investigating open-source GitHub issues, grounding conclusions in repository evidence, producing a constrained fix plan, generating a patch proposal, and validating it in an isolated historical workspace.

> **Status:** V1 complete, MCP integration complete, V2 Milestones 1–8 complete.  
> **Next:** V2 M9 — Evidence Sufficiency Calibration.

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
                                         │ apply patch + run pytest     │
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
- [ ] M9 — Evidence Sufficiency Calibration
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

The remaining repeated requests for runtime proof after a complete inspected call chain are treated as an **evidence calibration problem**, not another planner-special-casing problem. That is the focus of M9.

## Historical evaluation

V1/V2 development used real issues at historical pre-fix refs, including:

| Issue | Result |
|---|---|
| `fastapi/typer` #1787 | Exact root cause and exact one-line fix (`return rv`) |
| `Finsys/dockhand` #1162 | Exact failure mechanism; production strategy required broader preservation constraints |
| `vercel-labs/skills` #1808 | Exact failure mechanism; production strategy required broader compatibility constraints |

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

Run:

```bash
uv run python main.py
```

## Engineering notes

Detailed implementation/debugging history lives in:

```text
docs/V1_MILESTONES_DEBUGGING.md
docs/V2_MILESTONES_DEBUGGING.md
```

## License

MIT

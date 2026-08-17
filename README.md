# IssueTrace

IssueTrace is a LangGraph-based multi-agent system for investigating open-source GitHub issues and producing evidence-grounded fix plans.

The project is designed to behave less like a chatbot and more like a software-engineering investigation workflow: understand the issue, inspect the repository, gather evidence, adapt the investigation, form a root-cause hypothesis, and eventually produce a fix plan for human review.

> Current status: V1 development — Milestone 4 complete.

## Why IssueTrace?

A GitHub issue usually does not contain enough information to confidently propose a fix. A developer may need to inspect several files, trace code paths, check tests, compare expected and actual behavior, and revise hypotheses as new evidence appears.

IssueTrace is being built around that investigation loop:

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
Plan next investigation step
  ↓
...
  ↓
Root-Cause Analysis
  ↓
Fix Plan
  ↓
Human Review
```

The agentic behavior is the loop itself: observe, decide what evidence is needed next, use an appropriate tool, inspect the result, and adapt.

## Current V1 Scope

V1 starts with a repository and issue supplied by the user.

```text
Repository URL + Issue Number
            ↓
       Issue Triage
            ↓
   Repository Investigation
            ↓
      Evidence Gathering
            ↓
    Root-Cause Analysis
            ↓
        Fix Planner
            ↓
       Human-in-the-Loop
```

V1 is intentionally read-only. It does not automatically modify repositories, run arbitrary project code, open pull requests, or execute unsafe shell commands.

## Current Progress

### Milestone 1 — Project Foundation

- uv-managed Python project
- `src/` package layout
- Hatchling build configuration
- LangGraph `StateGraph`
- mock GitHub issue and repository data
- shared typed graph state

### Milestone 2 — Issue Triage Agent

- Groq integration
- `openai/gpt-oss-120b`
- strict JSON-schema structured output
- Pydantic issue triage model
- extraction of:
  - issue type
  - symptoms
  - expected behavior
  - actual behavior
  - error clues
  - reproduction clues

### Milestone 3 — Repository Investigation Tools

Implemented deterministic repository tools:

- `search_repository(query)`
- `read_file(path)`
- `find_tests(query)`

The tools are tested independently from the agent so tool failures can be distinguished from planning or routing failures.

### Milestone 4 — Bounded Investigation Loop

The Investigation Planner now:

1. reads the structured issue context,
2. reviews evidence gathered so far,
3. selects one repository action,
4. executes that action,
5. stores the observation in graph state,
6. replans based on new evidence.

Investigation history is accumulated with a LangGraph reducer and the loop has a hard investigation budget to prevent uncontrolled execution.

Example investigation trajectory:

```text
Round 1
read_file("src/auth/tokens.py")

Round 2
read_file("src/api/auth.py")

Round 3
read_file("tests/test_auth.py")
```

## Planned V1 Architecture

```text
START
  ↓
Load Issue
  ↓
Load Repository Metadata
  ↓
Issue Triage Agent
  ↓
Investigation Planner
  ↓
Repository Investigator
  ↓
Evidence / Findings
  ↓
Root-Cause Analyst
  ↓
Enough Evidence?
  ├── No  → Investigation Planner
  └── Yes → Fix Planner
                ↓
          Human-in-the-Loop
          ├── Approve
          ├── Investigate More
          └── Reject
```

## Planned Agent Roles

### Issue Triage Agent

Transforms raw issue text into structured problem information.

### Investigation Planner

Decides the single best next investigation step based on the issue and evidence collected so far.

### Repository Investigator

Executes safe, read-only repository operations selected by the planner.

### Root-Cause Analyst

Maintains evidence-backed hypotheses and determines whether the investigation has enough evidence to proceed.

### Fix Planner

Produces a grounded implementation plan, relevant files/functions, expected changes, test recommendations, risks, and uncertainty.

### Human Reviewer

Reviews the proposed plan and can approve it, reject it, or request further investigation.

## Evidence-First Design

IssueTrace is intended to distinguish between hypotheses and verified repository evidence.

Future findings will be represented with structured metadata such as:

```text
file path
symbol
line range
evidence type
observation
relevance
```

Root-cause conclusions should be tied to inspected code, tests, configuration, dependencies, issue content, or other traceable evidence rather than unsupported model assumptions.

## Tech Stack

- Python 3.12+
- LangGraph
- LangChain Groq integration
- Groq
- GPT-OSS 120B
- Pydantic
- python-dotenv
- uv
- Hatchling

Planned later:

- GitHub integration
- LangGraph persistence/checkpointing
- Human-in-the-loop interrupts
- MCP
- LangSmith tracing/evaluation
- FastAPI
- public demo deployment

## Project Structure

```text
open-source-issue-agent/
├── src/
│   └── issue_agent/
│       ├── __init__.py
│       ├── graph.py
│       ├── llm.py
│       ├── mock_data.py
│       ├── models.py
│       ├── state.py
│       └── tools.py
├── main.py
├── test_tools.py
├── pyproject.toml
├── uv.lock
├── .env
├── .gitignore
└── README.md
```

## Setup

Clone the repository and enter the project directory:

```bash
git clone <your-repository-url>
cd <repository-directory>
```

Install dependencies with uv:

```bash
uv sync
```

Create a `.env` file:

```env
GROQ_API_KEY=your_groq_api_key
```

Run the project:

```bash
uv run python main.py
```

Run the repository tool checks:

```bash
uv run python test_tools.py
```

## Current Demonstration Scenario

The current mock repository contains an authentication issue:

> An expired refresh token returns HTTP 500 instead of HTTP 401.

The investigation agent independently chose to inspect:

1. the token decoding implementation,
2. the API refresh-token flow,
3. the existing authentication tests.

The resulting evidence shows missing exception handling around token decoding and no dedicated expired-token regression test. Root-cause assessment and fix planning are deliberately left for the next project milestones rather than being inferred prematurely.

## Roadmap

- [x] Milestone 1 — Project skeleton and graph state
- [x] Milestone 2 — Structured issue triage
- [x] Milestone 3 — Repository search/read tools
- [x] Milestone 4 — Bounded adaptive investigation loop
- [ ] Milestone 5 — Root-cause hypotheses and evidence sufficiency
- [ ] Milestone 6 — Evidence-grounded fix planner
- [ ] Milestone 7 — Human-in-the-loop review and investigate-more routing
- [ ] Milestone 8 — Real public GitHub repositories/issues
- [ ] Milestone 9 — Persistence and checkpointing
- [ ] Milestone 10 — Evaluation across multiple real issues

After V1, the project is planned to be upgraded with MCP-based tooling and later capabilities such as controlled patch generation, test execution, and deployment.

## Safety and Scope

The initial version is deliberately conservative:

- read-only repository investigation,
- bounded investigation loops,
- no arbitrary shell execution,
- no automatic dependency installation,
- no automatic code changes,
- no pull-request creation,
- no destructive repository actions.

Future write operations will require explicit human approval.

## License

This project is licensed under the MIT License. See `LICENSE` for details.

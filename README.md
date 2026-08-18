# IssueTrace

IssueTrace is a LangGraph-based multi-agent system for investigating open-source GitHub issues and producing evidence-grounded fix plans.

The project is designed to behave less like a chatbot and more like a software-engineering investigation workflow: understand the issue, inspect the repository, gather evidence, adapt the investigation, form and challenge root-cause hypotheses, and produce a fix plan for human review.

> Current status: V1 development — Milestone 8 complete.

## Why IssueTrace?

A GitHub issue usually does not contain enough information to confidently propose a fix. A developer may need to inspect several files, trace code paths, read issue comments, check tests, compare expected and actual behavior, and revise hypotheses as new evidence appears.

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
Root-Cause Analysis
  ↓
Enough Evidence?
  ├── No  → Plan next investigation step
  └── Yes → Fix Plan
                ↓
          Human Review
```

The agentic behavior is the loop itself: observe, decide what evidence is needed next, use an appropriate tool, inspect the result, update the hypothesis, and adapt.

## Current V1 Scope

V1 starts with a public GitHub repository and issue supplied by the user.

```text
Repository URL + Issue Number
            ↓
       Load Issue + Comments
            ↓
       Issue Triage
            ↓
   Repository Investigation
            ↓
      Evidence Gathering
            ↓
    Root-Cause Analysis
            ↓
      Evidence Check
       ├── Continue
       ├── Sufficient
       └── Budget Exhausted
            ↓
        Fix Planner
            ↓
       Human-in-the-Loop
```

V1 is intentionally read-only. It does not automatically modify repositories, run arbitrary project code, open pull requests, install unknown dependencies, or execute unsafe shell commands.

## Current Progress

### Milestone 1 — Project Foundation

- uv-managed Python project
- `src/` package layout
- Hatchling build configuration
- LangGraph `StateGraph`
- shared typed graph state
- mock GitHub issue and repository data for early development

### Milestone 2 — Issue Triage Agent

- structured LLM output with Pydantic models
- issue classification
- extraction of:
  - issue type
  - symptoms
  - expected behavior
  - actual behavior
  - error clues
  - reproduction clues
- issue comments included as additional triage context

### Milestone 3 — Repository Investigation Tools

Implemented read-only repository tools:

- `search_repository(repo_url, query)`
- `read_file(repo_url, path)`
- `find_tests(repo_url, query, repo_files)`

The tools are tested independently from the agent so tool failures can be distinguished from planning, reasoning, or routing failures.

### Milestone 4 — Bounded Adaptive Investigation Loop

The Investigation Planner now:

1. reads structured issue context,
2. reviews previously gathered evidence,
3. chooses one repository action,
4. executes that action,
5. stores the observation in graph state,
6. replans based on new evidence.

Investigation history is accumulated with a LangGraph reducer and the loop has a hard investigation budget to prevent uncontrolled execution.

The planner is explicitly biased toward progressing from discovery to evidence:

```text
search_repository
        ↓
     read_file
        ↓
     read_file
        ↓
 read_file / find_tests
```

Repeated broad searches are discouraged when relevant uninspected candidate files are already known.

### Milestone 5 — Root-Cause Hypotheses and Evidence Sufficiency

IssueTrace maintains a structured root-cause hypothesis with:

- supporting evidence
- contradicting evidence
- missing evidence
- inferences
- confidence

Evidence and inference are deliberately separated.

A repository search result is treated only as a discovered candidate path. Its contents do not become evidence until the file is actually read.

Evidence sufficiency is also independent of the investigation budget:

```text
Enough evidence?
├── Yes → investigation complete
└── No
    ├── budget remains → continue investigation
    └── budget exhausted → stop as inconclusive
```

A bounded investigation is therefore not forced to produce a conclusion.

### Milestone 6 — Evidence-Grounded Fix Planner

The Fix Planner produces structured output including:

- fix summary
- files definitely to modify
- candidate files to modify
- recommended changes
- assumption-dependent changes
- tests to add or update
- implementation risks
- open questions
- implementation confidence

When evidence is incomplete, unverified implementation targets remain candidate files instead of being promoted to confirmed modification targets.

### Milestone 7 — Human-in-the-Loop Review

The graph now pauses before the final decision using LangGraph interrupts.

The human reviewer can choose:

- `approve`
- `reject`
- `investigate_more`

An `investigate_more` decision reopens the investigation with a small additional budget and feeds reviewer feedback back into the planner.

The graph currently uses an in-memory LangGraph checkpointer so interrupted execution can be resumed within the running workflow.

### Milestone 8 — Real Public GitHub Investigation

IssueTrace now works against real public GitHub repositories instead of only mock data.

Implemented GitHub integration includes:

- public issue loading
- issue comments
- repository metadata
- recursive repository tree discovery
- authenticated GitHub code search
- raw file retrieval
- repository test discovery
- safe GitHub repository URL parsing
- optional fine-grained GitHub PAT authentication

The investigation planner was hardened to prioritize evidence-producing actions:

1. read an already-discovered relevant file before searching again,
2. inspect files named by missing evidence when their paths are known,
3. use repository search primarily for discovery,
4. avoid consecutive searches unless the previous search produced no useful candidates,
5. never reread files already fully inspected.

## Real-World Validation

Milestone 8 was validated against a real Invoice Ninja issue:

> Tasks tab when viewing an invoice display incorrect time

The report described a mismatch where the Tasks tab displayed `1 h` while the billed amount represented `0.5 h`.

IssueTrace loaded the issue and its comments, then investigated the live repository. After planner improvements, the workflow followed a focused path similar to:

```text
Round 1
search_repository("Tasks tab invoice")

Round 2
read_file("app/Livewire/TasksTable.php")

Round 3
read_file(
  "resources/views/portal/ninja2020/components/livewire/tasks-table.blade.php"
)
```

The inspected view showed task duration rendered through:

```php
\Carbon\CarbonInterval::seconds($task->calcDuration())
    ->cascade()
    ->forHumans()
```

This connected the reported display behavior to the actual rendering path and allowed the investigation to stop early with sufficient evidence rather than consuming the full investigation budget.

The same real-world test also exposed and helped fix two important agent-design problems:

- investigation budget was initially influencing evidence sufficiency,
- the planner could repeatedly search instead of inspecting already discovered files.

Both were corrected as part of Milestone 8.

## Current Architecture

```text
START
  ↓
Load Issue + Comments
  ↓
Load Repository Metadata
  ↓
Issue Triage Agent
  ↓
Investigation Planner
  ↓
Repository Investigator
  ↓
Root-Cause Analyst
  ↓
Evidence Assessment
  ├── Insufficient + Budget Remaining
  │        ↓
  │   Investigation Planner
  │
  ├── Insufficient + Budget Exhausted
  │        ↓
  │   Inconclusive Investigation
  │
  └── Sufficient
           ↓
       Fix Planner
           ↓
     Human-in-the-Loop
     ├── Approve
     ├── Investigate More
     └── Reject
```

## Agent Roles

### Issue Triage Agent

Transforms the issue title, body, and comments into structured problem information.

### Investigation Planner

Chooses the single best next repository action based on the issue, current hypothesis, missing evidence, prior observations, known repository files, inspected files, and reviewer feedback.

### Repository Investigator

Executes safe, read-only repository operations selected by the planner.

### Root-Cause Analyst

Maintains evidence-backed hypotheses and distinguishes direct repository evidence from inference.

### Evidence Assessor

Determines whether the current evidence is genuinely sufficient to establish a likely failure mechanism.

It does not consider investigation budget or round limits.

### Fix Planner

Produces an evidence-grounded implementation plan with confirmed files, candidate files, recommended changes, test recommendations, risks, uncertainty, and confidence.

### Human Reviewer

Reviews the proposed plan and can approve it, reject it, or request further investigation.

## Evidence-First Design

IssueTrace distinguishes between evidence and inference.

Examples of direct evidence include:

- inspected source code
- inspected tests
- configuration
- dependency declarations
- issue descriptions
- issue comments
- directly observed repository structure

Examples of inference include:

- assumptions about framework behavior
- likely execution paths not yet traced
- suspected library behavior not verified in the repository
- guessed relationships between discovered files

A discovered file path is not evidence about its implementation until the file is read.

A plausible hypothesis is not considered sufficient merely because the investigation budget has been exhausted.

## Safety and Scope

The current version is deliberately conservative:

- read-only repository investigation
- bounded investigation loops
- no arbitrary shell execution
- no automatic dependency installation
- no automatic code changes
- no pull-request creation
- no destructive repository actions
- human review before future write-oriented capabilities

Future patching or repository write operations will require explicit human approval.

## Tech Stack

- Python 3.12+
- LangGraph
- LangChain
- Pydantic
- httpx
- python-dotenv
- uv
- Hatchling
- GitHub REST API

LLM providers used during development include:

- Groq with `openai/gpt-oss-120b`
- Google Generative AI models through LangChain

The LLM layer is kept separate from graph orchestration so provider and model choices can evolve without redesigning the workflow.

## Project Structure

```text
open-source-issue-agent/
├── src/
│   └── issue_agent/
│       ├── __init__.py
│       ├── github_client.py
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
git clone https://github.com/debojit11/IssueTrace.git
cd IssueTrace
```

Install dependencies with uv:

```bash
uv sync
```

Create a `.env` file.

Example:

```env
GROQ_API_KEY=your_groq_api_key
GOOGLE_API_KEY=your_google_api_key
GITHUB_TOKEN=your_github_token
```

`GITHUB_TOKEN` can be a fine-grained personal access token with read-only access to public repositories. Do not commit `.env` or any API tokens.

Run the project:

```bash
uv run python main.py
```

Run repository tool checks:

```bash
uv run python test_tools.py
```

## Roadmap

- [x] Milestone 1 — Project skeleton and graph state
- [x] Milestone 2 — Structured issue triage
- [x] Milestone 3 — Repository search/read tools
- [x] Milestone 4 — Bounded adaptive investigation loop
- [x] Milestone 5 — Root-cause hypotheses and evidence sufficiency
- [x] Milestone 6 — Evidence-grounded fix planner
- [x] Milestone 7 — Human-in-the-loop review and investigate-more routing
- [x] Milestone 8 — Real public GitHub repositories/issues
- [ ] Milestone 9 — Persistence and checkpointing
- [ ] Milestone 10 — Evaluation across multiple real issues

After V1, the project will continue into MCP integration, followed later by controlled capabilities such as patch generation, test execution, and deployment.

## Next Steps

The next V1 milestone is persistence and checkpointing beyond the current in-memory development workflow.

After that, IssueTrace will be evaluated across multiple real issues to measure:

- investigation quality
- evidence grounding
- root-cause accuracy
- unnecessary tool usage
- planner efficiency
- confidence calibration
- behavior when evidence remains inconclusive

## License

This project is licensed under the MIT License. See `LICENSE` for details.

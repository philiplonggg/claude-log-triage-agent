# Linux Incident Triage Agent

Claude investigates a folder of server logs with three read-only tools, then returns a
validated incident report. A deterministic check verifies every quoted line against the file.

## How it works

```mermaid
flowchart TD
    T[Incident ticket] --> M{Claude: need more evidence?}
    M -- yes, tool call --> R[list_logs / grep_logs / read_lines<br>one case folder, secrets redacted]
    R --> M
    M -- no, or 8 turns used --> P[Structured output: IncidentReport]
    P --> C[Python citation check]
```

## Run

Requires Python 3.10+. In PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
Copy-Item .env.example .env   # then put your API key in .env
.\.venv\Scripts\python -m src.agent fixtures\case_01_mysql_oom
.\.venv\Scripts\python -m evals.run_evals --model claude-haiku-5-5
.\.venv\Scripts\python -m pytest
```

The tests are offline: they use a fake API transport, so `pytest` needs no API key and
costs nothing. To run only the tests, skip the `.env` step.

## Design

- Tools only read the one case folder, block path traversal and redact keys and passwords.
- Tool schemas and the report schema are strict; the investigation loop is capped at 8 turns.
- Grading uses no LLM judge: exact cause category, exact `needs_more_evidence`, and whether
  each excerpt is exactly the whole cited line (ignoring indentation).

## Results (December 2026, synthetic logs, one run per case)

| | claude-haiku-5-5 | claude-sonnet-5-5 |
|---|---|---|
| Root-cause accuracy | 6/6 | 5/6 |
| Abstention accuracy | 6/6 | 5/6 |
| Citation validity | 100% | 100% |
| Average tool turns | 2.7 | 2.5 |
| Average seconds per case | 18 | 20 |
| Input tokens, six cases | 173,784 | 126,951 |
| Output tokens, six cases | 21,120 | 16,496 |
| Cost for six cases | $0.028 | $0.42 |
| Price per million tokens (input / output) | $0.10 / $0.50 | $2 / $10 |

Each model ran at its default effort level. Haiku's price applies to prompts up to 100K tokens.

### The case Sonnet missed

`case_06_insufficient` has nginx 502s ("upstream prematurely closed connection") and nothing
from the backend. Expected: `unknown`, `needs_more_evidence = true`. Sonnet answered `other`
and `false` in three of three repeat runs; Haiku answered as expected in three of three.

Sonnet did not invent a cause. It reported the closed connection as the immediate cause and
said the reason behind it was not in the logs. The schema's rule ("an established immediate
cause with an unexplained upstream reason is False") allows that reading, so this miss
measures an ambiguity in the rubric as much as a model difference.

One of those Sonnet repeats also had a citation that failed verification (6 of 7 valid).

## Limits

Six small, hand-written cases and one run for most of them. A perfect score means the cases
are not yet hard enough to separate the models, not that the agent is reliable on real logs.

# Operator agent

A small sales and delivery operator for a one-person business. It writes to prospects, answers them, books calls and passes agreed pilots on, inside rules its owner sets. Everything here runs in simulated markets and test mode: no real person has been written to and nothing has been sold.

| Read this | For |
|---|---|
| [OFFER.md](OFFER.md), [RULES.md](RULES.md) | what is sold and under which rules |
| [ARCHITECTURE.md](ARCHITECTURE.md), [CONTEXT.md](CONTEXT.md) | how it is built and what each agent sees |
| [AUTONOMY.md](AUTONOMY.md) | what it does alone, what waits, what it never does |
| [RESULTS.md](RESULTS.md), [FAILURES.md](FAILURES.md) | what happened, and what broke and was fixed |
| [CLAIMS.md](CLAIMS.md) | each claim with its file, the known gaps, a note to the owner |

## Start

Python 3.12.

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env      # then fill in the model service, and the relay key for Sim Hours
```

| To do this | Run |
|---|---|
| Tests (no model, no network) | `.venv/bin/python -m pytest -q` |
| The four simulated weeks | `.venv/bin/python -m market.week out/week` |
| Keep that run in the repository and count its results | `.venv/bin/python tools/keep_week.py out/week && .venv/bin/python tools/report.py week` |
| Evals, three plays of each case | `.venv/bin/python -m evals.run my-version -k 3` |
| Connect to Sim Hours | `.venv/bin/python run.py` |

## What it uses

- **Framework:** none for the agents. One executor (`opagent/operator.py`) runs agent records from `registry/agents/`. The official MCP Python SDK talks to Sim Hours, SQLite holds the state.
- **Models:** `gemini-3.5-flash-lite`, with `gemini-3.1-flash-lite` when the first is busy, through Google's free key. Early evals and practice runs used the same main model through OpenRouter, with `gpt-4.1-mini` as fallback. Any OpenAI-compatible service works; set it in `.env`, and set `LLM_RPM` if your plan limits calls a minute.

## Whose code

- `opagent/relay.py` and `opagent/world.py` are adapted from my Week 2 delivery harness (`trp2-harness`): the relay connection, the retrying MCP client and the scrubbing of tokens from logs.
- Everything else was written for this project, with Claude (Claude Code) as the coding assistant.
- Libraries are in `requirements.txt`.

## Folders

`opagent/` the system · `registry/` agents, owner, products, tools and their schemas · `market/` simulated prospects and the owner's script · `evals/` cases, runner, results · `week/` the submitted sales weeks, also copied to `memory/` and `traces/` · `runs/` earlier runs kept as evidence, with the Sim Hours practice runs in `runs/sim-hours-practice/` and the graded ones in `runs/sim-hours-final/` · `tools/` counting and checking · `tests/`

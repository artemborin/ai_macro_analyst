# Interactive Market Analyst

Use this workflow when you want to ask deeper follow-up questions about the
latest macro/market context without resuming the production synthesis agent.

## Prerequisite: run the daily pipeline

Run the full pipeline before starting a fresh analyst session:

```bash
conda run -n macro-analyst python src/data/run_daily.py
```

This runs the data steps and the agent steps, producing the market context file
that the analyst session uses as its required input.

If the data artifacts are already current and you only need to regenerate the
agent outputs:

```bash
conda run -n macro-analyst python src/data/run_daily.py --agents-only
```

This is also the right retry command after a partial run where steps 1-4
succeeded but the LLM-backed agent steps failed:

```bash
conda run -n macro-analyst python src/data/run_daily.py --agents-only --agent-provider codex --model gpt-5.5
```

If you only want to refresh data artifacts and skip LLM calls:

```bash
conda run -n macro-analyst python src/data/run_daily.py --data-only
```

Provider selection for the pipeline uses the same provider names:

```bash
conda run -n macro-analyst python src/data/run_daily.py --agent-provider codex
```

When running the Codex provider from inside another Codex-controlled shell,
nested `codex exec` may need to run outside the command sandbox. From a normal
terminal, the same command should not need special handling.

## Start a fresh analyst session

```bash
conda run -n macro-analyst python -m src.agents.chat analyst
```

This builds a context pack from the latest `data/output/market_context_*.yaml`,
starts a new interactive analyst session, saves the session ID, and opens the
provider CLI.

## Start from a specific market context date

```bash
conda run -n macro-analyst python -m src.agents.chat analyst --as-of 2026-05-23
```

The date must have an exact `data/output/market_context_YYYY-MM-DD.yaml` file.
The command does not silently fall back to another date.

## Override the default provider

```bash
conda run -n macro-analyst python -m src.agents.chat analyst --agent-provider codex
```

Optionally select a model for the fresh analyst session:

```bash
conda run -n macro-analyst python -m src.agents.chat analyst --agent-provider codex --model gpt-5.5
```

## Resume the latest analyst discussion

```bash
conda run -n macro-analyst python -m src.agents.chat analyst --resume
```

This resumes the latest saved `analyst` session. It does not rebuild the context
pack. Start a fresh analyst session when you want the latest market artifacts.

## List saved sessions

```bash
conda run -n macro-analyst python -m src.agents.chat --list
conda run -n macro-analyst python -m src.agents.chat analyst --list
```

Analyst session records include the seeded `as_of_date` when available.

## Context packs

Fresh analyst sessions write inspectable context packs to:

```text
data/analyst_context/analyst_context_YYYY-MM-DD.md
```

The pack includes the market context, matching or latest-valid stats, stance,
news context, news digest, narrative/concept essentials, and the reference
catalog when available.

## Prompt alerts

Agent runs print prompt diagnostics in the pipeline output:

```text
Prompt: 2,516 system + 55,069 user = 57,585 chars
Context: essentials=9 narratives, 6 concepts; full files omitted
Warning: Prompt is 57,585 chars, above 25,000; latency may increase.
Prompt manifest: data/prompt_context/market_2026-05-25.yaml
```

Prompt manifests are also saved under:

```text
data/prompt_context/
```

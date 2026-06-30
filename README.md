# AI Macro Analyst

AI Macro Analyst is a batch research pipeline for building structured macro
and market context that can inform credit-market analysis. It ingests market
data, central-bank communications, and macro-news signals, then uses LLM-backed
agents to produce machine-readable context about regimes, narratives,
scenarios, and sector transmission channels.

The project is not a trading system. It does not make issuer-level
recommendations, execute trades, or provide investment advice.

## What It Produces

The main output is a dated YAML document:

```text
data/output/market_context_YYYY-MM-DD.yaml
```

The output is designed to answer:

```text
What macro or market narratives change the prior for 1-week to 3-month credit spread changes?
```

At a high level, the schema contains:

- `market_regime`: rates, credit, and liquidity regime labels
- `dominant_narratives`: active macro/market narratives with evidence
- `scenarios`: plausible paths, probabilities, channels, and indicators
- `sector_impacts`: sector-level credit transmission effects

## Pipeline

The daily pipeline is orchestrated by `src/data/run_daily.py`.

```text
1. Market snapshot       FRED + yfinance + ECB CISS
2. Central-bank RSS      Fed + ECB speeches/statements
3. News digest           Google News RSS fetch + classification
4. Market stats          changes, z-scores, percentiles, regime bands
5. Stance updater        LLM-updated Fed/ECB stance document
6. News context          LLM-updated macro-news theme document
7. Market synthesizer    LLM-generated market context YAML
```

Steps 1-4 are deterministic data steps. Steps 5-7 call a configured CLI LLM
provider.

## Public Repo Data Policy

This repository intentionally does not include production data artifacts or
full private prompt-data definitions.

Ignored locally:

- `data/`: snapshots, RSS pulls, historical CSVs, prompt manifests, sessions,
  stats, news digests, and generated outputs
- `docs/concepts/`: full concept definitions
- `docs/narratives/`: full narrative templates
- `docs/reference/raw/`: raw PDFs, HTML, and text downloads

Small synthetic fixtures are committed under:

```text
examples/pipeline/toy/
```

Use those fixtures for tests, demos, and public examples.

A sample final output is included at:

```text
examples/pipeline/toy/output/market_context_2026-06-05.yaml
```

## Quickstart

Create an environment and install dependencies:

```bash
conda create -n macro-analyst python=3.12
conda activate macro-analyst
pip install -r requirements.txt
```

Copy the environment template:

```bash
cp .env.example .env
```

For live data runs, set `FRED_API_KEY` in `.env`. Agent steps also require the
selected CLI provider to be installed and authenticated, such as `codex` or
`claude`.

Run tests:

```bash
conda run -n macro-analyst python -m unittest discover -s tests
```

If optional Telegram dependencies are not installed, Telegram-specific tests
are skipped.

Build toy market stats:

```bash
conda run -n macro-analyst python -m src.data.market_stats \
  --data-dir examples/pipeline/toy/historical \
  --snapshot-dir examples/pipeline/toy/snapshots \
  --output-dir examples/pipeline/toy/stats \
  --run-date 2026-06-07
```

Dry-run the agent prompt pipeline with only toy fixtures and no LLM calls:

```bash
conda run -n macro-analyst python -m src.data.run_daily \
  --agents-only \
  --dry-run \
  --example-root examples/pipeline/toy
```

Inspect the committed sample final output:

```bash
sed -n '1,220p' examples/pipeline/toy/output/market_context_2026-06-05.yaml
```

Run the live data-only pipeline:

```bash
conda run -n macro-analyst python src/data/run_daily.py --data-only
```

Run the full live pipeline:

```bash
conda run -n macro-analyst python src/data/run_daily.py --agent-provider codex
```

## Agent Providers

The agent adapter supports:

- `codex`
- `claude`

Select a provider and optional model:

```bash
conda run -n macro-analyst python src/data/run_daily.py \
  --agent-provider codex \
  --model gpt-5.5
```

## Optional Features

The public MVP is the batch pipeline above. Additional local interfaces are
kept as optional extensions with separate dependency files.

Install dashboard dependencies:

```bash
pip install -r requirements-dashboard.txt
```

Run the Dash dashboard:

```bash
conda run -n macro-analyst python src/dashboard/app.py
```

The dashboard expects local historical data under `data/`, which is ignored in
this public repository.

Install Telegram interface dependencies:

```bash
pip install -r requirements-telegram.txt
```

Telegram setup requires `TELEGRAM_BOT_TOKEN` and `TELEGRAM_ALLOWED_USERS` in
`.env`.

Install reference-corpus fetching dependencies:

```bash
pip install -r requirements-reference.txt
```

## Scheduling

`run_scheduled.sh` can run the pipeline directly or install a cron job.

```bash
./run_scheduled.sh
./run_scheduled.sh --install
./run_scheduled.sh --status
```

Portable scheduler settings can be supplied with environment variables:

- `MACRO_ANALYST_CONDA_BASE`
- `MACRO_ANALYST_CONDA_ENV`
- `MACRO_ANALYST_LOG_DIR`
- `MACRO_ANALYST_CRON_SCHEDULE`
- `NVM_DIR`

## Repository Layout

```text
src/data/        data pulls, news pipeline, stats, and daily orchestration
src/agents/      LLM provider adapter and synthesis/update agents
src/dashboard/   optional Dash dashboard
src/telegram/    optional Telegram analyst interface
docs/            public docs, workflows, reference summaries, news rules
examples/        synthetic fixtures for public tests and demos
tests/           unit tests
```

## Before Publishing Your Fork

Check the staged file list before publishing:

```bash
git add -n .
git status --short --ignored
```

Make sure real data, secrets, local logs, raw downloaded references, and private
concept/narrative definitions are not staged.

## Disclaimer

This project is a research prototype for macro and credit-market context
generation. It is not investment advice, a recommendation service, or a
complete risk-management system. Outputs may be incomplete or wrong and should
be independently verified before any financial use.

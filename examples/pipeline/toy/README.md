# Toy Pipeline Fixtures

This directory contains small, synthetic fixtures for running prompt and stats
paths without the ignored production data directories.

Tracked here:

- `historical/`: tiny historical CSV inputs for `DataManager`
- `snapshots/`: one market snapshot overlay
- `stats/`: generated stats fixture built from the toy historical data
- `stance/`, `rss/`, `news/`, `news_context/`: prompt inputs for agent steps
- `docs/concepts/`, `docs/narratives/`: minimal examples of ignored prompt data
- `output/`: sample final `market_context` output matching the pipeline contract

Build toy stats:

```bash
conda run -n macro-analyst python -m src.data.market_stats \
  --data-dir examples/pipeline/toy/historical \
  --snapshot-dir examples/pipeline/toy/snapshots \
  --output-dir examples/pipeline/toy/stats \
  --run-date 2026-06-07
```

Dry-run the agent prompt pipeline without live data or LLM calls:

```bash
conda run -n macro-analyst python -m src.data.run_daily \
  --agents-only \
  --dry-run \
  --example-root examples/pipeline/toy
```

Inspect the sample final output:

```bash
sed -n '1,220p' examples/pipeline/toy/output/market_context_2026-06-05.yaml
```

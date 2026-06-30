# Onboarding a New Narrative

When analyst reports, market commentary, or data patterns surface a theme
that doesn't map to any existing narrative in `docs/narratives/`, use this
checklist to evaluate and onboard it.

## 1. Triage

- [ ] **Is this genuinely new?** Check existing narratives — the theme may
      already be a sub-case. ("Dedollarisation" is NOT the same as
      "geopolitical_shock" even though geopolitics drives it — the
      transmission channel is different.)
- [ ] **Does it have a credit transmission channel?** If you can't draw a
      line from the narrative to HY/IG spreads within 1-3 months, it's
      macro commentary, not an actionable narrative for this system.
- [ ] **Is it persistent or episodic?** Persistent themes (dedollarisation,
      deglobalisation) get a narrative file. One-off events belong as a
      `historical_precedents` entry on an existing narrative.

## 2. Define the narrative

Create a YAML file in `docs/narratives/` following the canonical structure:

```yaml
name: snake_case_name
type: category  # rates | credit | geopolitical | structural | commodity
description: >
  1-3 sentences. What is the narrative, and why does it matter for credit?

trigger_conditions:
  # Observable market signals that activate this narrative.
  # Must reference indicators available in the data pipeline (src/data/config.py)
  # or flag new indicators needed.

confirming_signals:
  # Secondary evidence that the narrative is gaining traction.

historical_precedents:
  # At least one episode with dates, data, and credit impact.

credit_sectors_affected:
  # Which sectors are hit, which benefit, and through what channel.

scenarios_to_generate:
  # 2-4 severity scenarios with spread impact estimates.

indicators_to_watch:
  # Specific series + timeframes to monitor going forward.
```

## 3. Check data coverage

- [ ] List every indicator referenced in `trigger_conditions` and
      `confirming_signals`.
- [ ] Cross-reference against `FRED_SERIES` and `YFINANCE_TICKERS` in
      `src/data/config.py`.
- [ ] For any indicator NOT in the pipeline: note it in a `data_gaps`
      field at the bottom of the narrative YAML. These are candidates for
      future data source additions.

## 4. Add supporting references

- [ ] Identify 1-3 foundational documents (academic papers, BIS/IMF
      publications, central bank research) that explain the mechanism.
- [ ] Add them to `docs/reference/catalog.yaml` under the appropriate
      category, following the existing format (`id`, `title`, `source`,
      `url`, `why`).
- [ ] If the narrative references a historical episode not yet documented,
      consider adding it to the `episodes` section of the catalog.

## 5. Validate

- [ ] **Trigger test**: Look at the last 2-3 times this narrative was
      active. Do the `trigger_conditions` fire correctly on historical
      data? Do they false-positive on non-events?
- [ ] **Credit link test**: In those episodes, did spreads actually move
      in the direction and magnitude your scenarios predict?
- [ ] **Overlap test**: Run through existing narratives — does the new one
      share >50% of trigger conditions with another? If so, consider
      merging or clearly delineating when each applies.

## 6. Integrate

- [ ] Add the narrative to any relevant concept files in `docs/concepts/`
      if it changes how a concept should be evaluated (e.g., dedollarisation
      affects `credit_liquidity` through the USD funding channel).
- [ ] Update `AGENTS.md` scope section if the narrative opens a new
      category not currently listed.

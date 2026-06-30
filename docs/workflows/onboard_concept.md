# Onboarding a New Concept

Concepts are the structural building blocks of the system — they define
indicators, thresholds, interpretation rules, and credit transmission
channels. Unlike narratives (which are event-driven stories), concepts
are persistent frameworks used to classify and interpret market state.

Existing concepts: `market_regime`, `rates_expectations`, `credit_liquidity`,
`refinancing_window`, `oil_shock`.

## 1. Triage

- [ ] **Is this a concept or a narrative?** Concepts define *how to measure
      and interpret* a market dimension. Narratives define *what happens
      when* a specific pattern appears. If it has trigger conditions and
      scenarios, it's a narrative. If it has thresholds, interpretation
      rules, and indicator mappings, it's a concept.
- [ ] **Does it overlap with existing concepts?** New concepts should cover
      a distinct analytical dimension. If >50% of the indicators overlap
      with an existing concept, consider extending that concept instead.
- [ ] **Does it feed into narratives or regime classification?** A concept
      that doesn't connect to any narrative or to the `market_regime`
      classification is likely too abstract for this system.

## 2. Define the concept

Create a YAML file in `docs/concepts/` following the canonical structure:

```yaml
name: snake_case_name
description: >
  1-3 sentences. What does this concept measure, and why does it matter
  for credit market analysis?

indicators:
  primary:
    # Core indicators that define the concept.
    # Must reference indicators in src/data/config.py or flag gaps.
    - indicator_name: description of what it measures in this context

  secondary:
    # Supporting indicators that confirm or nuance the primary signal.

  derived:
    # Computed metrics (ratios, spreads, differences).
    metric_name:
      formula: "how to compute from primary indicators"
      description: what it captures

thresholds:
  # Named levels with numeric boundaries and interpretation.
  # Use historical calibration — reference specific episodes.
  indicator_name:
    level_1: "<X — interpretation"
    level_2: "X-Y — interpretation"
    level_3: ">Y — interpretation"

interpretation:
  # Named states or patterns with data signatures.
  state_name:
    description: what this state means
    data_signature:
      - observable condition 1
      - observable condition 2
    historical_episodes:
      - "YYYY-MM: brief description with data"
    credit_transmission: >
      How this state affects HY/IG credit spreads.

historical_episodes:
  # 2-4 episodes showing the concept in action.
  # Must be post-1995. Include actual data values.

credit_transmission_channels:
  # How changes in this concept flow through to credit markets.
  channel_name:
    description: mechanism
    most_affected: which sectors/issuers
    leading_indicator: what to watch
```

Not every concept needs every field — adapt the structure to what makes
sense. `oil_shock` uses `shock_types` instead of `interpretation`.
`market_regime` uses `dimensions` with `values` and `rules`.

## 3. Check data coverage

- [ ] List every indicator referenced.
- [ ] Cross-reference against `FRED_SERIES` and `YFINANCE_TICKERS` in
      `src/data/config.py`.
- [ ] For indicators NOT in the pipeline: note them in a `data_gaps`
      field. These are candidates for future data source additions.
- [ ] For derived metrics: verify the formula components are all available.

## 4. Calibrate thresholds

- [ ] Thresholds must be calibrated against historical data, not guessed.
      Reference specific dates and values.
- [ ] Include at least one "stress" episode and one "benign" episode
      to anchor the range.
- [ ] Prefer simple, round thresholds over false precision.

## 5. Connect to the framework

- [ ] **Narratives**: Which existing narratives reference or should
      reference this concept? Update their `related_concepts` or
      `confirming_signals` if the concept provides a useful input.
- [ ] **Regime classification**: Does this concept contribute to
      `market_regime` dimensions? If so, note how.
- [ ] **Other concepts**: Does this concept interact with existing ones?
      (e.g., `refinancing_window` depends on `rates_expectations` and
      `credit_liquidity`). Document the relationship.

## 6. Validate

- [ ] **Backtest**: For 2-3 historical episodes, do the thresholds and
      interpretation rules produce the correct state classification?
- [ ] **False positive check**: Are there periods where the concept
      would have signaled stress that didn't materialise in credit?
      If so, what additional confirming indicator would filter it?
- [ ] **Completeness**: Can you classify the current market state using
      only the indicators and rules defined? If not, what's missing?

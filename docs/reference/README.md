# Reference Corpus

Static collection of high-signal macro analysis documents used to ground the system's reasoning in actual source material rather than LLM parametric knowledge.

## Purpose

Every claim the system makes about macro-credit transmission should be traceable to a document in this corpus. When the system says "higher-for-longer rates compress refinancing windows for BB-rated issuers," that reasoning should come from a referenced framework or historical episode — not from what the model "knows."

## Structure

```
reference/
├── frameworks/       # Analytical frameworks for macro → credit transmission
├── episodes/         # Detailed case studies of historical macro events
├── central_banks/    # How to interpret central bank communication
└── market_mechanics/ # How credit markets actually work (structure, flows, plumbing)
```

## Document format

Each reference document is a YAML file with this structure:

```yaml
title: Short descriptive title
source: Author or institution
source_url: URL if freely available (empty string if not)
date: Original publication date or "timeless" for frameworks
relevance: Why this matters for credit macro signals

content: |
  The actual analytical content, distilled to what's useful for
  the system. Not a full copy of the source — a structured extraction
  of the key insights, frameworks, and data points.

key_claims:
  - claim: A specific, testable assertion
    evidence: What supports it
    conditions: When it holds / when it breaks

applications:
  - Maps to specific concepts, narratives, or regime classifications
    in the system
```

## Curation principles

1. **Signal over volume.** 30 high-quality documents beat 300 mediocre ones.
2. **Distill, don't copy.** Extract the analytical framework, not the prose.
3. **Cite the original.** Always link to the source so a human can verify.
4. **Test claims against data.** If a framework says X predicts Y, our historical data should confirm it.
5. **Update when wrong.** If a historical episode invalidates a framework, note the exception.

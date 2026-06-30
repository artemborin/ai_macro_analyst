# Interactive Market Analyst Session

## Purpose

The current chat workflow resumes the same non-interactive agent session that
produced a pipeline artifact such as `market_context_YYYY-MM-DD.yaml`. That
works for simple follow-up questions, but it couples exploratory analysis to a
production synthesis run whose prompt is optimized for strict YAML output.

The new workflow should create an on-demand interactive analyst session. The
session is a separate consumer of the latest market artifacts, not a resumed
producer. Its job is to help the user understand the current macro and credit
market regime, inspect evidence, explore scenarios, and reason about
transmission channels without changing the daily pipeline.

## Goals

- Keep the daily pipeline behavior unchanged.
- Spawn an analyst only when requested.
- Seed the analyst with a deterministic, inspectable context pack.
- Save the analyst session ID so the user can resume the same discussion later.
- Make the analyst explicitly aware of repo scope: macro and sector context,
  not issuer-level trading decisions.
- Keep every material claim grounded in supplied artifacts or clearly marked as
  inference.

## Non-Goals

- Do not replace `market_synthesizer.py`.
- Do not automatically create analyst sessions during daily runs.
- Do not make the analyst fetch live data during chat startup.
- Do not include the full raw reference corpus in the first implementation.
- Do not produce issuer-level buy/sell/short recommendations.

## User Workflow

Initial launch:

```bash
conda run -n macro-analyst python -m src.agents.chat analyst
```

Launch for a specific context date:

```bash
conda run -n macro-analyst python -m src.agents.chat analyst --as-of 2026-05-23
```

Resume the latest analyst discussion:

```bash
conda run -n macro-analyst python -m src.agents.chat analyst --resume
```

Provider selection should follow the existing chat pattern:

```bash
conda run -n macro-analyst python -m src.agents.chat analyst --agent-provider codex
```

## Architecture

Add a new logical agent type: `analyst`.

Unlike `stance`, `news`, and `market`, this agent does not generate a pipeline
artifact. It creates a chat session seeded from existing artifacts and then
execs into the provider's interactive CLI.

Recommended modules:

- `src/agents/analyst_context.py`
  - Selects artifacts for an `as_of` date.
  - Builds and saves the context pack.
  - Returns context metadata for session storage.
- `src/agents/analyst_session.py`
  - Defines the analyst system prompt and kickoff message.
  - Starts a new provider session using the existing CLI adapter where possible.
  - Resumes the newly created provider session interactively.
- `src/agents/chat.py`
  - Adds `analyst` as a supported agent.
  - Routes `analyst --resume` to normal session resume.
  - Routes `analyst` without `--resume` to fresh context-pack creation and
    session spawn.
- `src/agents/sessions.py`
  - Extends saved metadata without breaking existing session records.

## Context Pack

The context pack should be a markdown file saved under:

```text
data/analyst_context/analyst_context_YYYY-MM-DD.md
```

It should be deterministic and easy to inspect. For the first implementation,
include these sections:

1. Analyst instructions and scope guardrails.
2. Source manifest with paths and timestamps.
3. Final `market_context_YYYY-MM-DD.yaml`.
4. Matching or latest-valid `stats_YYYY-MM-DD.yaml`.
5. Current or dated central bank stance.
6. Current or dated news context.
7. Matching or latest-valid macro news digest.
8. Narrative templates from `docs/narratives/*.yaml`.
9. Concept definitions from `docs/concepts/*.yaml`.
10. Reference corpus catalog and selected structured reference summaries.

The pack should not include all raw reference text or PDFs by default. It can
include the reference catalog so the analyst knows what grounding material
exists, but it must not imply that omitted raw sources were included.

## Artifact Selection

Default behavior:

- Choose the latest `data/output/market_context_*.yaml`.
- Use its `as_of_date` as the context date.
- Prefer same-date artifacts when available.
- Fall back to latest prior or current artifacts for optional inputs.

Required artifact:

- `data/output/market_context_YYYY-MM-DD.yaml`

Optional artifacts:

- stats
- stance
- news context
- news digest
- narrative templates
- concept definitions
- reference catalog

If optional artifacts are missing, the context pack should include a clear
`Missing Sources` section and the analyst prompt should warn the model not to
infer details from missing inputs.

If stats freshness metadata indicates stale or carried-forward data, place that
metadata near the top of the context pack.

## Analyst Prompt

The analyst should be prompted as an interactive macro and credit market
research assistant. It should:

- Help the user understand current regime classification, dominant narratives,
  scenario probabilities, and sector transmission channels.
- Cite the source artifact behind material claims.
- Distinguish direct evidence from inference.
- Highlight uncertainty, stale data, conflicting evidence, and missing inputs.
- Use the supplied reference summaries to explain mechanisms and historical
  analogies.
- Avoid issuer-level trading recommendations.
- Avoid introducing live news, market prices, or external facts unless the user
  explicitly asks for a fresh data lookup outside this workflow.

The kickoff user message should ask the model to acknowledge the context and
invite questions, not to produce another market context YAML document.

## Provider Behavior

Claude:

1. Start a non-interactive message with the analyst prompt and context pack,
   using a newly generated session ID.
2. Save the returned session ID.
3. Exec `claude --resume <session_id>`.

Codex:

1. Start `codex exec` with the analyst prompt and context pack.
2. Capture `thread.started.thread_id`.
3. Save the thread ID.
4. Exec `codex resume --include-non-interactive <thread_id>`.

The first turn should be bounded and should not run expensive computation. It is
only session seeding.

## Session Metadata

Existing session records should keep working. New `analyst` records should add
optional metadata:

```yaml
- agent: analyst
  session_id: provider-session-id
  provider: codex
  model: gpt-5.5
  date: "2026-05-25"
  timestamp: "2026-05-25T12:00:00"
  as_of_date: "2026-05-23"
  context_path: data/analyst_context/analyst_context_2026-05-23.md
  source_paths:
    - data/output/market_context_2026-05-23.yaml
    - data/stats/stats_2026-05-22.yaml
```

`list_sessions()` should tolerate records without these fields.

## Error Handling

- If no market context exists for the requested date, exit with a clear message
  suggesting the daily pipeline command.
- If provider startup fails, keep the generated context pack and report its path.
- If session seeding succeeds but interactive resume fails, save the session
  metadata and print the manual resume command.
- If a requested `--as-of` date has no exact market context, fail rather than
  silently using another date.

## Testing

Unit tests should cover:

- latest market context selection
- exact `--as-of` selection
- missing required market context
- missing optional artifacts
- context pack contents and source manifest
- session metadata with optional analyst fields
- `chat.py` routing for `analyst`, `analyst --resume`, and existing agents
- provider command construction for seed-then-resume behavior

Manual smoke test:

```bash
conda run -n macro-analyst python -m src.agents.chat analyst --as-of 2026-05-23
```

Expected result: an interactive provider session opens and can answer questions
using the seeded market context without asking the user to paste artifacts.

# Camaleón — provider-neutral capability router

Camaleón is an experimental, deterministic routing core for agent capabilities. It separates **what a task needs** from **which provider or connector can execute it**.

## Current scope

- Read a local JSON capability registry.
- Filter candidates by required capabilities and availability.
- Apply explicit policy preferences (for example, local-first or no-paid-services).
- Rank candidates deterministically and explain every decision.
- Run without model calls, API keys, network access, or paid credits.

## Architecture boundary

1. **Task contract** — required capabilities and constraints.
2. **Capability registry** — declared capabilities, provider, adapter identifier, cost class, and availability.
3. **Policy selector** — deterministic filtering and ranking.
4. **Adapter layer (not implemented yet)** — executes a selected connector after explicit authorization.
5. **Verifier (not implemented yet)** — checks returned evidence and reports failures.

A registry entry is a declaration, not proof that a connector is authenticated or operational. The prototype never claims an adapter is connected merely because it appears in the registry.

## Run

Requires Python 3.10+ and only the standard library.

```bash
python -m camaleon.cli --registry camaleon/registry.example.json \
  --capability image.edit --capability video.enhance \
  --policy no_paid --json
```

Exit codes: `0` candidate selected, `2` no compatible candidate or invalid input.

## Safety

- Selection only; no external actions are performed.
- No secrets are stored in the registry.
- Destructive-risk candidates are rejected by default; `--allow-destructive` only permits selection and never executes an adapter. Actual destructive execution must require a separate authorization gate.\n- Paid execution is outside this prototype and must require a separate authorization gate.
- Missing evidence is treated as unknown, not as success.

## Status

Prototype v0.1: registry parsing, capability matching, policy filtering, deterministic ranking, decision trace, and unit tests. Real connector adapters, live health checks, authentication discovery, and execution verification remain future work.

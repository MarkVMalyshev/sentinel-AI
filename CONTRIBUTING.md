# Contributing

## Branching

- Create feature branches from `main`.
- Keep PRs focused; one logical change per commit, imperative messages.

## Local checks before push

```powershell
cd backend
.venv\Scripts\python -m compileall app
.venv\Scripts\python -m pytest
```

## Design rules that PRs must respect

- Raw `events` are immutable; derived data lives in its own tables.
- Core logic (signals → classifier → trajectory → interventions) stays
  deterministic and explainable — no LLM calls inside `app/engine/`.
- Engine decisions use **event time**, never wall-clock, so replay and
  simulation stay faithful.
- Intervention copy: concrete observations, no shame, no moralizing.
  See docs/PSYCHOLOGY.md before changing message pools.
- Extension: no in-memory service-worker state — everything via
  `chrome.storage.session` + `chrome.alarms` (MV3 workers are ephemeral).

## Security and privacy

- Never commit `.env`, API keys, or `*.db`.
- Keep the backend bound to 127.0.0.1; do not add CORS middleware.
- Data is local-first; the only egress is the user-invoked companion call.

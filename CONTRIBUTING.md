# Contributing

## Branching

- Create feature branches from `main`.
- Keep PRs focused and small when possible.

## Commit style

- Use clear, imperative commit messages.
- Prefer one logical change per commit.

Examples:

- `Add trigger profile learning from replay annotations`
- `Add backend unit tests for classifier and trajectory`

## Local checks before push

```powershell
cd backend
python -m compileall app
python -m pytest -q
```

## Security and privacy

- Do not commit `.env`, API keys, or local databases.
- Keep data local-first and explainable.
